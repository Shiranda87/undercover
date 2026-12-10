import sqlite3
from contextlib import closing

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agent import __main__ as cli
from agent import main
from agent.queue_agent import QueueRun, work_queue
from agent.tests.test_agent import StubModel, call


@pytest.fixture(autouse=True)
def three_waiting(database, monkeypatch):
    """Leave only CLM-1001, CLM-1002 and CLM-1003 waiting, and fail without retrying."""
    with closing(sqlite3.connect(database)) as db, db:
        db.execute(
            "UPDATE claims SET status = 'decided'"
            " WHERE claim_id NOT IN ('CLM-1001', 'CLM-1002', 'CLM-1003')"
        )
    monkeypatch.setattr(main, "MODEL_RETRIES", 0)
    monkeypatch.setattr(main, "RETRY_DELAY", 0)


def decide(claim_id, decision="refer", payout=0.0):
    return [
        call(
            "record_decision",
            claim_id=claim_id,
            decision=decision,
            payout=payout,
            section="Section 3, Trip Delay",
            reason="Covered.",
        ),
        AIMessage(content="Done."),
    ]


def todos(status, *claim_ids):
    return [{"content": claim_id, "status": status} for claim_id in claim_ids]


def stubs(queue, claims):
    return StubModel(replies=iter(queue)), StubModel(replies=iter(claims))


def claim(client, claim_id):
    return client.get(f"/api/claims/{claim_id}").json()


def run(client):
    return client.get("/api/runs/current").json()


def results(stub):
    """What the queue agent's tools told it, in order."""
    return [m.text for m in stub.prompts[-1] if isinstance(m, ToolMessage)]


def reminders(stub):
    """What the check for missed claims told the queue agent."""
    return [m.text for m in stub.prompts[-1][2:] if isinstance(m, HumanMessage)]


def test_a_whole_run(client, capsys):
    queue, claims = stubs(
        [
            call("list_claims"),
            call("update_todos", todos=todos("to_do", "CLM-1003", "CLM-1001")),
            call("work_claim", claim_id="CLM-1003"),
            call("work_claim", claim_id="CLM-1001"),
            call("work_claim", claim_id="CLM-1002"),
            call(
                "update_todos",
                todos=todos("done", "CLM-1003", "CLM-1001", "CLM-1002"),
            ),
            call("finish_run", summary="Three claims worked: 1 approve, 2 refer."),
            AIMessage(content="Finished."),
        ],
        [
            *decide("CLM-1003"),
            *decide("CLM-1001", "approve", 420.0),
            *decide("CLM-1002"),
        ],
    )
    work_queue(None, queue, claims)

    assert capsys.readouterr().out.splitlines() == [
        "CLM-1003  refer  $0.00",
        "CLM-1001  approve  $420.00",
        "CLM-1002  refer  $0.00",
        "Worked 3 claims. Three claims worked: 1 approve, 2 refer.",
    ]
    listed = results(queue)[0]
    assert listed.startswith("CLM-1001  trip_delay  $420.00")
    assert listed.endswith("This run may start 3 more claims.")
    current = run(client)
    assert current["max_claims"] == 3
    assert current["todos"] == todos("done", "CLM-1003", "CLM-1001", "CLM-1002")
    assert current["finished_at"] is not None
    threads = {claim(client, c)["thread_id"] for c in ("CLM-1001", "CLM-1002")}
    assert len(threads) == 2
    assert claim(client, "CLM-1001")["payment"]["amount"] == 420.0
    assert client.get("/api/claims/CLM-1003/steps").json()


def test_the_cap_leaves_the_rest_waiting(client, capsys):
    queue, claims = stubs(
        [
            call("work_claim", claim_id="CLM-1001"),
            call("work_claim", claim_id="CLM-1002"),
            call("work_claim", claim_id="CLM-1003"),
            AIMessage(content="Two claims worked; the cap was reached."),
        ],
        [*decide("CLM-1001"), *decide("CLM-1002")],
    )
    work_queue(2, queue, claims)

    assert "Refused: this run is capped at 2 claims" in results(queue)[-1]
    assert claim(client, "CLM-1003")["status"] == "waiting"
    assert claim(client, "CLM-1003")["thread_id"] is None
    assert run(client)["summary"] == "Two claims worked; the cap was reached."
    assert capsys.readouterr().out.splitlines()[-1] == (
        "Worked 2 claims. Two claims worked; the cap was reached."
    )


def test_a_failed_claim_is_tried_again_after_the_others(client, capsys):
    queue, claims = stubs(
        [
            call("work_claim", claim_id="CLM-1001"),
            call("work_claim", claim_id="CLM-1002"),
            AIMessage(content="All done."),
            call("work_claim", claim_id="CLM-1001"),
            call("finish_run", summary="Two claims referred."),
            AIMessage(content="Finished."),
        ],
        [TimeoutError("timed out"), *decide("CLM-1002"), *decide("CLM-1001")],
    )
    work_queue(2, queue, claims)

    assert capsys.readouterr().out.splitlines() == [
        "CLM-1001  failed, back in the queue: TimeoutError: timed out",
        "CLM-1002  refer  $0.00",
        "CLM-1001  refer  $0.00",
        "Worked 2 claims. Two claims referred.",
    ]
    assert reminders(queue) == [
        "Before you finish: CLM-1001 still need working in this run. "
        "Work them, update the to-do list, then call finish_run."
    ]
    assert claim(client, "CLM-1001")["status"] == "decided"
    assert claim(client, "CLM-1001")["attempts"] == 1
    assert claim(client, "CLM-1003")["status"] == "waiting"


def test_a_claim_that_fails_twice_is_left_for_a_handler(client):
    queue, claims = stubs(
        [
            call("update_todos", todos=todos("to_do", "CLM-1001")),
            call("work_claim", claim_id="CLM-1001"),
            call("work_claim", claim_id="CLM-1001"),
            call("update_todos", todos=todos("left_for_handler", "CLM-1001")),
            call("finish_run", summary="CLM-1001 was left for a handler."),
            AIMessage(content="Finished."),
        ],
        [TimeoutError("timed out"), ConnectionError("provider down")],
    )
    work_queue(1, queue, claims)

    assert claim(client, "CLM-1001")["status"] == "needs_handler"
    assert run(client)["todos"] == todos("left_for_handler", "CLM-1001")
    assert "failed twice, left for a handler" in results(queue)[2]


def test_finish_run_refuses_while_claims_are_missed(client):
    queue, claims = stubs(
        [
            call("finish_run", summary="Nothing to do."),
            call("work_claim", claim_id="CLM-1002"),
            call("finish_run", summary="One claim referred."),
            AIMessage(content="Finished."),
        ],
        decide("CLM-1002"),
    )
    work_queue(1, queue, claims)

    assert results(queue)[0] == (
        "Refused: these claims are still to work: CLM-1001, CLM-1002, CLM-1003"
    )
    assert run(client)["summary"] == "One claim referred."


def test_nothing_waiting(capsys, database):
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("UPDATE claims SET status = 'decided'")
    work_queue(5, StubModel(replies=iter([])))
    assert capsys.readouterr().out == "No claims are waiting.\n"


def test_command_line(monkeypatch, capsys):
    caps = []
    monkeypatch.setattr(cli, "work_queue", caps.append)
    monkeypatch.setattr(cli, "work_claim", lambda claim_id: f"{claim_id}  refer  $0.00")
    cli.main(["--max", "5"])
    cli.main([])
    cli.main(["CLM-1001"])
    assert caps == [5, None]
    assert capsys.readouterr().out == "CLM-1001  refer  $0.00\n"


def test_queue_tools_are_named_after_backend_operations(client):
    operations = {
        operation["operationId"]
        for path in client.get("/openapi.json").json()["paths"].values()
        for operation in path.values()
    }
    names = [t.name for t in QueueRun(3, None).tools()]
    assert names == ["list_claims", "update_todos", "work_claim", "finish_run"]
    assert set(names) - operations == {"work_claim"}
