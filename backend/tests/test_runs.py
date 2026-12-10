TODOS = [
    {"content": "CLM-1003: medical bill in Lisbon", "status": "done"},
    {"content": "CLM-1001: delayed flight from Rome", "status": "in_progress"},
    {"content": "CLM-1002: stolen camera", "status": "to_do"},
]


def start_run(client, max_claims=5):
    return client.post("/api/runs", json={"max_claims": max_claims})


def test_no_run_yet(client):
    assert client.get("/api/runs/current").status_code == 404


def test_a_run_with_its_to_do_list(client):
    run = start_run(client).json()
    assert run["max_claims"] == 5
    assert run["todos"] == []
    assert run["finished_at"] is None

    path = f"/api/runs/{run['run_id']}"
    assert client.put(f"{path}/todos", json={"todos": TODOS}).status_code == 200
    current = client.get("/api/runs/current").json()
    assert current["run_id"] == run["run_id"]
    assert current["todos"] == TODOS

    finished = client.post(f"{path}/finish", json={"summary": "Worked 3 claims."})
    assert finished.json()["summary"] == "Worked 3 claims."
    assert finished.json()["finished_at"] is not None
    assert client.post(f"{path}/finish", json={"summary": "Again."}).status_code == 409
    assert client.put(f"{path}/todos", json={"todos": []}).status_code == 409


def test_the_latest_run_is_current(client):
    start_run(client)
    second = start_run(client, 2).json()
    assert client.get("/api/runs/current").json()["run_id"] == second["run_id"]


def test_run_rules(client):
    run_id = start_run(client).json()["run_id"]
    bad = [{"content": "CLM-1001", "status": "maybe"}]
    assert (
        client.put(f"/api/runs/{run_id}/todos", json={"todos": bad}).status_code == 422
    )
    assert client.put("/api/runs/99/todos", json={"todos": []}).status_code == 404
    assert client.post("/api/runs/99/finish", json={"summary": "x"}).status_code == 404
    assert start_run(client, 0).status_code == 422


def test_a_new_run_releases_claims_left_in_progress(client):
    for claim_id in ("CLM-1001", "CLM-1002"):
        client.post(f"/api/claims/{claim_id}/start", json={"thread_id": "crashed"})
    client.post(
        "/api/claims/CLM-1002/decision",
        json={
            "decision": "decline",
            "payout": 0,
            "section": "Section 9",
            "reason": "Excluded.",
        },
    )
    start_run(client)
    first = client.get("/api/claims/CLM-1001").json()
    assert (first["status"], first["attempts"]) == ("waiting", 1)
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert steps[-1]["content"] == "Left in progress by an earlier run"
    assert client.get("/api/claims/CLM-1002").json()["status"] == "decided"
