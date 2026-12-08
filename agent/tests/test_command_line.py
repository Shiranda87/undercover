import agent.__main__ as command_line

REASONS = {"reason": "Not covered.", "policy_section": "3. Trip Delay"}


def test_no_argument_works_every_waiting_claim_in_order(client, monkeypatch, capsys):
    client.post("/api/claims/CLM-1002/start")
    worked = []

    def run(claim_id, thread_id):
        worked.append((claim_id, thread_id))
        client.post(f"/api/claims/{claim_id}/start")
        client.post(f"/api/claims/{claim_id}/decline", json=REASONS)

    monkeypatch.setattr(command_line, "run", run)
    command_line.main([])
    expected = ["CLM-1001", *(f"CLM-{number}" for number in range(1003, 1026))]
    assert [claim_id for claim_id, _ in worked] == expected
    assert len({thread_id for _, thread_id in worked}) == 24
    printed = capsys.readouterr().out.splitlines()
    assert printed[0] == "CLM-1001  decline"
    assert len(printed) == 24
    command_line.main([])
    assert capsys.readouterr().out == "No claims are waiting.\n"


def test_one_claim_id_works_that_claim(client, monkeypatch, capsys):
    worked = []
    monkeypatch.setattr(
        command_line, "run", lambda claim_id, _: worked.append(claim_id)
    )
    command_line.main(["CLM-1004"])
    assert worked == ["CLM-1004"]
    assert capsys.readouterr().out == "CLM-1004  not finished, back in the queue\n"


def test_a_claim_that_is_not_waiting_is_not_worked(client, monkeypatch, capsys):
    client.post("/api/claims/CLM-1004/start")
    worked = []
    monkeypatch.setattr(
        command_line, "run", lambda claim_id, _: worked.append(claim_id)
    )
    command_line.main(["CLM-1004"])
    assert worked == []
    assert capsys.readouterr().out == "CLM-1004 is not waiting.\n"


def test_the_outcome_of_each_kind_of_decision(client):
    approval = {"payout": 420.0, **REASONS}
    client.post("/api/claims/CLM-1001/start")
    client.post("/api/claims/CLM-1001/approve", json=approval)
    client.post("/api/claims/CLM-1001/pay", json={"amount": 420.0})
    assert command_line.outcome("CLM-1001") == "CLM-1001  approve  $420.00  paid"
    client.post("/api/claims/CLM-1003/start")
    client.post("/api/claims/CLM-1003/approve", json={**approval, "payout": 3750.0})
    assert command_line.outcome("CLM-1003") == (
        "CLM-1003  approve  $3,750.00  waiting for sign-off"
    )
    client.post("/api/claims/CLM-1002/start")
    client.post("/api/claims/CLM-1002/refer", json=REASONS)
    assert command_line.outcome("CLM-1002") == "CLM-1002  refer"
