import httpx
import pytest
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage

from agent import __main__ as cli
from agent import api, harness
from agent.tests.stubs import StubModel, call, decide
from agent.tools import CLAIM_TOOLS


def script(claim_id, policy_id, customer_id, decision="refer", payout=0.0, *extra):
    return StubModel(
        replies=iter(
            [
                call("get_claim", claim_id=claim_id),
                call("get_policy", policy_id=policy_id),
                call("get_claim_history", customer_id=customer_id),
                *decide(claim_id, decision, payout, *extra),
            ]
        )
    )


def claim(client, claim_id):
    return client.get(f"/api/claims/{claim_id}").json()


def steps(client, claim_id, kind=None):
    found = client.get(f"/api/claims/{claim_id}/steps").json()
    return [s for s in found if kind is None or s["kind"] == kind]


def test_tools_are_named_after_backend_operations(client):
    operations = {
        operation["operationId"]
        for path in client.get("/openapi.json").json()["paths"].values()
        for operation in path.values()
    }
    names = [t.name for t in CLAIM_TOOLS]
    assert names == [
        "get_claim",
        "get_policy",
        "get_claim_history",
        "list_sections",
        "read_section",
        "search_documents",
        "record_decision",
        "pay_claim",
    ]
    assert set(names) <= operations


def test_get_instructions(client):
    instructions = client.get("/api/instructions").json()
    assert instructions["queue"].startswith("# UnderCover Agent: running the queue")
    assert instructions["claim"].startswith("# UnderCover Agent: working a claim")
    for text in instructions.values():
        assert "## 10. How we work out your payment" not in text


def test_a_claim_approved_and_paid_within_the_limit(client):
    paying = call("pay_claim", text="Paying now.", claim_id="CLM-1001", amount=420.0)
    stub = script("CLM-1001", "POL-2001", "CUS-3001", "approve", 420.0, paying)
    assert harness.run_claim("CLM-1001", "thread-1", stub) == "Decision: approve."

    decided = claim(client, "CLM-1001")
    assert decided["status"] == "decided"
    assert decided["thread_id"] == "thread-1"
    assert decided["payment"]["amount"] == 420.0

    recorded = steps(client, "CLM-1001")
    assert [s["kind"] for s in recorded] == [
        *(["tool_call", "tool_result"] * 4),
        "message",
        "tool_call",
        "tool_result",
        "message",
    ]
    assert recorded[0]["content"] == 'get_claim(claim_id="CLM-1001")'
    assert recorded[1]["content"].startswith('get_claim: {"claim_id": "CLM-1001"')
    assert recorded[8]["content"] == "Paying now."
    assert recorded[9]["content"] == 'pay_claim(claim_id="CLM-1001", amount=420.0)'
    assert recorded[-1]["content"] == "Decision: approve."
    assert {s["thread_id"] for s in recorded} == {"thread-1"}


def test_the_claim_agent_gets_its_instructions_from_the_backend(client):
    stub = script("CLM-1003", "POL-2003", "CUS-3003")
    harness.run_claim("CLM-1003", "thread-1", stub)
    system = stub.prompts[0][0]
    assert isinstance(system, SystemMessage)
    assert system.content == client.get("/api/instructions").json()["claim"]


def test_a_refusal_goes_back_to_the_model(client):
    paying = call("pay_claim", claim_id="CLM-1002", amount=1350.0)
    stub = script("CLM-1002", "POL-2002", "CUS-3002", "approve", 1350.0, paying)
    harness.run_claim("CLM-1002", "thread-2", stub)

    refusal = stub.prompts[-1][-1]
    assert isinstance(refusal, ToolMessage)
    assert refusal.status == "error"
    assert refusal.text == (
        "Refused: 403: A payout over $1,000.00 needs a handler's sign-off"
    )
    assert claim(client, "CLM-1002")["status"] == "waiting_for_sign_off"
    assert claim(client, "CLM-1002")["payment"] is None


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_declines_and_referrals_are_not_paid(client, decision):
    harness.run_claim(
        "CLM-1003", "thread-3", script("CLM-1003", "POL-2003", "CUS-3003", decision)
    )
    decided = claim(client, "CLM-1003")
    assert (decided["status"], decided["decision"]["decision"]) == ("decided", decision)
    assert decided["payment"] is None


def test_a_claim_must_be_waiting(client):
    harness.run_claim(
        "CLM-1003", "thread-3", script("CLM-1003", "POL-2003", "CUS-3003")
    )
    with pytest.raises(api.ApiError, match="409: Claim CLM-1003 is not waiting"):
        harness.run_claim("CLM-1003", "thread-4", StubModel(replies=iter([])))


def test_the_claim_agent_looks_up_the_manual_and_the_wording(client):
    lookups = [
        call("search_documents", query="repeat"),
        call("list_sections", document="manual"),
        call("read_section", document="manual", number=9),
        call("read_section", document="wording", number=3),
        call("read_section", document="wording", number=99),
    ]
    stub = StubModel(replies=iter([*lookups, *decide("CLM-1001")]))
    harness.run_claim("CLM-1001", "thread-1", stub)

    assert [s["content"] for s in steps(client, "CLM-1001", "source")] == [
        "Claims manual, section 9: Repeat claims",
        "Policy wording, section 3: Trip Delay",
    ]
    results = [s["content"] for s in steps(client, "CLM-1001", "tool_result")]
    assert '"title": "Repeat claims"' in results[0]
    assert results[4] == (
        "read_section: Refused: 404: Section 99 of the wording not found"
    )


def test_work_claim_reports_in_one_line(client):
    stub = script("CLM-1002", "POL-2002", "CUS-3002", "approve", 1350.0)
    line = harness.work_claim("CLM-1002", stub)
    assert line == "CLM-1002  approve  $1,350.00  waiting for sign-off"


def test_a_failed_claim_goes_back_then_is_left_for_a_handler(client):
    def failing():
        return StubModel(replies=iter([TimeoutError("timed out")] * 3))

    line = harness.work_claim("CLM-1001", failing())
    assert line == "CLM-1001  failed, back in the queue: TimeoutError: timed out"
    assert (
        claim(client, "CLM-1001")["status"],
        claim(client, "CLM-1001")["attempts"],
    ) == (
        "waiting",
        1,
    )

    line = harness.work_claim("CLM-1001", failing())
    assert line.startswith("CLM-1001  failed twice, left for a handler:")
    assert claim(client, "CLM-1001")["status"] == "needs_handler"
    assert [e["content"] for e in steps(client, "CLM-1001", "error")] == [
        "TimeoutError: timed out"
    ] * 2
    assert harness.work_claim("CLM-1001", failing()).startswith(
        "CLM-1001  not started: ApiError: 409"
    )


def test_a_claim_with_no_decision_goes_back_in_the_queue(client):
    stub = StubModel(replies=iter([AIMessage(content="I give up.")]))
    assert harness.work_claim("CLM-1001", stub) == (
        "CLM-1001  failed, back in the queue:"
        " The agent finished without recording a decision"
    )


def test_a_claim_that_reaches_its_call_limit_goes_back_in_the_queue(
    client, monkeypatch
):
    monkeypatch.setattr(harness, "CLAIM_MODEL_CALLS", 2)
    stub = StubModel(replies=iter([call("get_claim", claim_id="CLM-1001")] * 3))
    line = harness.work_claim("CLM-1001", stub)
    assert line.startswith("CLM-1001  failed, back in the queue")


def test_a_claim_decided_before_a_failure_is_paid_once(client):
    approval = decide("CLM-1001", "approve", 420.0)[0]
    stub = StubModel(replies=iter([approval, *[ConnectionError("provider down")] * 3]))
    assert harness.work_claim("CLM-1001", stub) == "CLM-1001  approve  $420.00"
    decided = claim(client, "CLM-1001")
    assert (decided["status"], decided["attempts"]) == ("decided", 0)
    assert decided["payment"]["amount"] == 420.0
    again = harness.work_claim("CLM-1001", StubModel(replies=iter([])))
    assert again == "CLM-1001  approve  $420.00"
    assert claim(client, "CLM-1001")["payment"]["amount"] == 420.0


def test_a_provider_error_is_retried(client):
    stub = script("CLM-1003", "POL-2003", "CUS-3003")
    stub.replies = iter([ConnectionError("502 from the provider"), *stub.replies])
    assert harness.work_claim("CLM-1003", stub) == "CLM-1003  refer  $0.00"
    assert claim(client, "CLM-1003")["attempts"] == 0


def test_command_line_for_one_claim(monkeypatch, capsys):
    monkeypatch.setattr(cli, "work_claim", lambda claim_id: f"{claim_id}  refer  $0.00")
    cli.main(["CLM-1001"])
    assert capsys.readouterr().out == "CLM-1001  refer  $0.00\n"


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert harness.model().model_name == "deepseek/deepseek-v4.1-flash"
    assert harness.model().reasoning_effort == "low"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert harness.model().model_name == "openrouter/free"


def test_a_server_error_is_reported_as_one_not_as_a_refusal(monkeypatch):
    failing = httpx.MockTransport(
        lambda _: httpx.Response(500, text="Internal Server Error")
    )
    monkeypatch.setattr(
        api, "client", lambda: httpx.Client(base_url=api.BASE_URL, transport=failing)
    )
    with pytest.raises(httpx.HTTPStatusError, match="500 Internal Server Error"):
        api.list_sections("wording")
