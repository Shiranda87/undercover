import pytest
from langchain_core.messages import AIMessage

from agent import main, tools
from agent.tests.stub import StubModel, calls, stub
from backend.main import app

REASONS = {
    "reason": "The flight was canceled and the delay ran 19 hours. Receipts match.",
    "policy_section": "3. Trip Delay",
}
READ = [
    calls(("get_claim", {"claim_id": "CLM-1001"})),
    calls(("get_policy", {"policy_id": "POL-2001"})),
    calls(("get_customer", {"customer_id": "CUS-3001"})),
]
HELD = "A payout over $1,000.00 needs a handler's sign-off."
BACK = "The agent did not finish this claim, so it is back in the queue."


def approve(claim_id, payout):
    return calls(("approve_claim", {"claim_id": claim_id, "payout": payout, **REASONS}))


def pay(claim_id, amount):
    return calls(("pay_claim", {"claim_id": claim_id, "amount": amount}))


def steps(client, claim_id):
    listed = client.get(f"/api/claims/{claim_id}/steps").json()
    return [(step["title"], step["detail"]) for step in listed]


def test_a_small_claim_goes_straight_through(client):
    closing = "I approved CLM-1001 for $420.00 and paid it."
    model = stub(
        *READ,
        approve("CLM-1001", 420.0),
        pay("CLM-1001", 420.0),
        AIMessage(content=closing),
    )
    assert main.run("CLM-1001", "thread-1", model) == closing
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == "approve"
    assert claim["decision"]["payout"] == 420.0
    assert claim["decision"]["reason"] == REASONS["reason"]
    assert claim["payment"]["amount"] == 420.0
    assert steps(client, "CLM-1001") == [
        ("Read claim CLM-1001", ""),
        ("Read policy POL-2001", ""),
        ("Read the claim history of customer CUS-3001", ""),
        ("Approve for $420.00", "Approved for $420.00."),
        ("Pay $420.00", "Paid $420.00."),
        ("Finished", closing),
    ]


def test_tools_called_together_each_get_a_step(client):
    together = calls(
        ("get_policy", {"policy_id": "POL-2001"}),
        ("get_customer", {"customer_id": "CUS-3001"}),
    )
    model = stub(
        together,
        calls(("decline_claim", {"claim_id": "CLM-1001", **REASONS})),
        AIMessage(content="Done."),
    )
    main.run("CLM-1001", "thread-1", model)
    recorded = steps(client, "CLM-1001")
    assert set(recorded[:2]) == {
        ("Read policy POL-2001", ""),
        ("Read the claim history of customer CUS-3001", ""),
    }
    assert recorded[2:] == [("Decline", "Declined."), ("Finished", "Done.")]


def test_a_tool_called_wrongly_is_a_step_and_the_run_goes_on(client):
    model = stub(
        calls(("get_policy", {"claim_id": "CLM-1001"})),
        calls(("approve_claim", {"claim_id": "CLM-1001", "payout": "a lot"})),
        calls(("look_up_weather", {"city": "Rome"})),
        calls(("decline_claim", {"claim_id": "CLM-1001", **REASONS})),
        AIMessage(content="Done."),
    )
    main.run("CLM-1001", "thread-1", model)
    recorded = steps(client, "CLM-1001")
    assert [title for title, _ in recorded] == [
        "Call get_policy",
        "Call approve_claim",
        "Call look_up_weather",
        "Decline",
        "Finished",
    ]
    assert "policy_id" in recorded[0][1]
    assert client.get("/api/claims/CLM-1001").json()["status"] == "decided"


def test_a_large_payout_is_held_when_the_agent_tries_to_pay(client):
    model = stub(
        approve("CLM-1003", 3750.0),
        pay("CLM-1003", 3750.0),
        AIMessage(content="Approved, and waiting for a handler."),
    )
    main.run("CLM-1003", "thread-1", model)
    claim = client.get("/api/claims/CLM-1003").json()
    assert claim["status"] == "waiting_for_sign_off"
    assert claim["decision"]["payout"] == 3750.0
    assert claim["payment"] is None
    assert steps(client, "CLM-1003")[:2] == [
        (
            "Approve for $3,750.00",
            "Approved for $3,750.00. The payment waits for a handler's sign-off.",
        ),
        ("Pay $3,750.00", HELD),
    ]


@pytest.mark.parametrize(
    ("tool", "title", "answer"),
    [
        ("decline_claim", "Decline", "Declined."),
        ("refer_claim", "Refer to a handler", "Referred to a handler."),
    ],
)
def test_a_claim_is_declined_or_referred(client, tool, title, answer):
    model = stub(
        calls((tool, {"claim_id": "CLM-1013", **REASONS})),
        AIMessage(content="Done."),
    )
    main.run("CLM-1013", "thread-1", model)
    claim = client.get("/api/claims/CLM-1013").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["decision"] == tool.removesuffix("_claim")
    assert claim["decision"]["reason"] == REASONS["reason"]
    assert claim["decision"]["policy_section"] == "3. Trip Delay"
    assert claim["payment"] is None
    assert steps(client, "CLM-1013")[0] == (title, answer)


def test_a_run_without_a_decision_puts_the_claim_back(client):
    model = stub(*READ, AIMessage(content="I think this one is covered."))
    main.run("CLM-1001", "thread-1", model)
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "waiting"
    assert claim["decision"] is None
    assert steps(client, "CLM-1001")[-2:] == [
        ("Finished", "I think this one is covered."),
        ("Stopped early", BACK),
    ]


def test_a_failed_run_puts_the_claim_back_and_raises(client):
    def out_of_credit():
        yield READ[0]
        raise RuntimeError("out of credit")

    with pytest.raises(RuntimeError, match="out of credit"):
        main.run("CLM-1001", "thread-1", StubModel(messages=out_of_credit()))
    assert client.get("/api/claims/CLM-1001").json()["status"] == "waiting"
    assert steps(client, "CLM-1001") == [
        ("Read claim CLM-1001", ""),
        ("Stopped early", BACK),
    ]


def test_a_run_that_fails_before_the_payment_puts_the_claim_back(client):
    def out_of_credit():
        yield approve("CLM-1001", 420.0)
        raise RuntimeError("out of credit")

    with pytest.raises(RuntimeError, match="out of credit"):
        main.run("CLM-1001", "thread-1", StubModel(messages=out_of_credit()))
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "waiting"
    assert claim["decision"] is None
    assert claim["payment"] is None
    assert steps(client, "CLM-1001") == [
        ("Approve for $420.00", "Approved for $420.00."),
        ("Stopped early", BACK),
    ]


def test_an_approval_the_agent_never_pays_puts_the_claim_back(client):
    model = stub(approve("CLM-1001", 420.0), AIMessage(content="Approved."))
    main.run("CLM-1001", "thread-1", model)
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "waiting"
    assert claim["decision"] is None


def test_a_claim_that_is_not_waiting_cannot_be_run(client):
    client.post("/api/claims/CLM-1001/start")
    with pytest.raises(Exception, match="409"):
        main.run("CLM-1001", "thread-1", stub(AIMessage(content="Done.")))
    assert client.get("/api/claims/CLM-1001").json()["status"] == "in_progress"


def test_the_prompt_is_the_instructions_and_the_policy_wording(client):
    model = stub(
        calls(("decline_claim", {"claim_id": "CLM-1013", **REASONS})),
        AIMessage(content="Done."),
    )
    main.run("CLM-1013", "thread-1", model)
    prompt = model.prompts[0]
    assert prompt.startswith("# Instructions for the UnderCover Agent")
    assert "# UnderCover Travel Insurance: Policy Wording" in prompt
    assert "## 10. How we work out your payment" in prompt
    assert "manual" not in prompt.lower()


def test_a_refused_tool_call_tells_the_model_why(client):
    assert tools.pay_claim.invoke({"claim_id": "CLM-1001", "amount": 420.0}) == (
        "CLM-1001 is not approved."
    )
    assert tools.get_claim.invoke({"claim_id": "CLM-9999"}) == (
        '{"detail":"No claim CLM-9999"}'
    )
    refused = tools.approve_claim.invoke(
        {"claim_id": "CLM-1001", "payout": 0, **REASONS}
    )
    assert "greater than 0" in refused


def test_every_tool_is_an_operation_of_the_api():
    operations = {
        operation["operationId"]
        for methods in app.openapi()["paths"].values()
        for operation in methods.values()
    }
    assert {tool.name for tool in tools.TOOLS} <= operations
    assert {tool.name for tool in tools.TOOLS} == set(main.STEPS)


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"


def test_the_model_waits_out_a_rate_limit_that_resets_each_minute(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    retries = main.model().max_retries
    assert retries is not None
    # The client doubles its wait from half a second up to 8 seconds, and may
    # cut each wait by a quarter.
    shortest = sum(0.75 * min(0.5 * 2**attempt, 8) for attempt in range(retries))
    assert shortest > 60
