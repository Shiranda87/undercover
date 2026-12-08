import json
from contextlib import closing

from backend import db

REASONS = {
    "reason": "The delay ran past the waiting period. The receipts match.",
    "policy_section": "3. Trip Delay",
}
HELD = "A payout over $1,000.00 needs a handler's sign-off."


def post(client, claim_id, action, body=None):
    return client.post(f"/api/claims/{claim_id}/{action}", json=body)


def approve(client, claim_id, payout):
    post(client, claim_id, "start")
    return post(client, claim_id, "approve", {"payout": payout, **REASONS})


def pay(client, claim_id, amount):
    return post(client, claim_id, "pay", {"amount": amount})


def claim(client, claim_id):
    return client.get(f"/api/claims/{claim_id}").json()


def change_company(setting, value):
    with closing(db.connect()) as connection:
        company = json.loads(db.setting(connection, "company"))
        company[setting] = value
        query = "UPDATE settings SET value = ? WHERE name = 'company'"
        connection.execute(query, (json.dumps(company),))
        connection.commit()


def test_start_moves_a_waiting_claim_to_in_progress(client):
    response = post(client, "CLM-1001", "start")
    assert response.json()["status"] == "in_progress"
    assert response.json()["message"] == "CLM-1001 is in progress."
    again = post(client, "CLM-1001", "start")
    assert again.status_code == 409
    assert again.json() == {"detail": "CLM-1001 is not waiting."}


def test_steps_are_kept_in_order(client):
    first = {"title": "Read claim CLM-1001", "detail": ""}
    second = {"title": "Pay $420.00", "detail": "Paid $420.00."}
    post(client, "CLM-1001", "steps", first)
    added = post(client, "CLM-1001", "steps", second).json()
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert steps == added
    assert [step["title"] for step in steps] == [first["title"], second["title"]]
    assert [step["number"] for step in steps] == [1, 2]
    assert steps[1]["detail"] == "Paid $420.00."
    assert steps[0]["at"].endswith("+00:00")


def test_steps_need_a_claim(client):
    step = {"title": "Read claim CLM-9999", "detail": ""}
    assert post(client, "CLM-9999", "steps", step).status_code == 404
    assert client.get("/api/claims/CLM-9999/steps").status_code == 404


def test_a_small_payout_goes_straight_through(client):
    approved = approve(client, "CLM-1001", 420.00).json()
    assert approved["status"] == "in_progress"
    assert approved["message"] == "Approved for $420.00."
    paid = pay(client, "CLM-1001", 420.00).json()
    assert paid["message"] == "Paid $420.00."
    assert paid["status"] == "decided"
    assert paid["decision"]["decision"] == "approve"
    assert paid["decision"]["payout"] == 420.0
    assert paid["decision"]["reason"] == REASONS["reason"]
    assert paid["decision"]["policy_section"] == "3. Trip Delay"
    assert paid["payment"]["amount"] == 420.0
    assert paid["sign_off"] is None
    row = client.get("/api/claims").json()[0]
    assert (row["decision"], row["payout"], row["paid"]) == ("approve", 420.0, True)


def test_a_large_payout_is_held_and_cannot_be_paid(client):
    approved = approve(client, "CLM-1003", 3750.00).json()
    assert approved["status"] == "waiting_for_sign_off"
    assert approved["message"] == (
        "Approved for $3,750.00. The payment waits for a handler's sign-off."
    )
    blocked = pay(client, "CLM-1003", 3750.00)
    assert blocked.status_code == 403
    assert blocked.json() == {"detail": HELD}
    held = claim(client, "CLM-1003")
    assert held["status"] == "waiting_for_sign_off"
    assert held["payment"] is None


def test_the_limit_itself_needs_no_sign_off(client):
    assert approve(client, "CLM-1001", 1000.00).json()["status"] == "in_progress"
    assert pay(client, "CLM-1001", 1000.00).json()["status"] == "decided"
    held = approve(client, "CLM-1002", 1000.01).json()
    assert held["status"] == "waiting_for_sign_off"
    assert pay(client, "CLM-1002", 1000.01).status_code == 403


def test_the_limit_comes_from_the_company_settings(client):
    change_company("payout_approval_limit", 500.00)
    assert approve(client, "CLM-1001", 600.00).json()["status"] == (
        "waiting_for_sign_off"
    )
    blocked = pay(client, "CLM-1001", 600.00)
    assert blocked.status_code == 403
    assert blocked.json()["detail"].startswith("A payout over $500.00")


def test_only_an_approved_claim_can_be_paid(client):
    waiting = pay(client, "CLM-1001", 420.00)
    assert waiting.status_code == 409
    assert waiting.json() == {"detail": "CLM-1001 is not approved."}
    post(client, "CLM-1001", "start")
    post(client, "CLM-1001", "decline", REASONS)
    assert pay(client, "CLM-1001", 420.00).status_code == 409


def test_a_payment_must_match_the_approved_payout(client):
    approve(client, "CLM-1001", 420.00)
    wrong = pay(client, "CLM-1001", 400.00)
    assert wrong.status_code == 409
    assert wrong.json() == {
        "detail": "The approved payout for CLM-1001 is $420.00, not $400.00."
    }
    assert claim(client, "CLM-1001")["payment"] is None


def test_a_held_payout_cannot_be_paid_in_parts(client):
    approve(client, "CLM-1003", 3750.00)
    assert pay(client, "CLM-1003", 900.00).status_code == 409
    assert claim(client, "CLM-1003")["payment"] is None


def test_a_claim_is_paid_once(client):
    approve(client, "CLM-1001", 420.00)
    pay(client, "CLM-1001", 420.00)
    again = pay(client, "CLM-1001", 420.00)
    assert again.status_code == 409
    assert again.json() == {"detail": "CLM-1001 is already paid."}


def test_a_sign_off_pays_the_held_payout(client):
    approve(client, "CLM-1003", 3750.00)
    signed = post(client, "CLM-1003", "sign-off", {"handler_id": "HND-01"}).json()
    assert signed["status"] == "decided"
    assert signed["message"] == "Signed off by Dana Whitfield. Paid $3,750.00."
    assert signed["payment"]["amount"] == 3750.0
    assert signed["sign_off"]["handler_id"] == "HND-01"
    assert signed["sign_off"]["name"] == "Dana Whitfield"
    again = post(client, "CLM-1003", "sign-off", {"handler_id": "HND-01"})
    assert again.status_code == 409
    assert again.json() == {"detail": "CLM-1003 is not waiting for sign-off."}


def test_a_sign_off_needs_a_held_claim_and_a_handler(client):
    approve(client, "CLM-1001", 420.00)
    small = post(client, "CLM-1001", "sign-off", {"handler_id": "HND-01"})
    assert small.status_code == 409
    approve(client, "CLM-1003", 3750.00)
    unknown = post(client, "CLM-1003", "sign-off", {"handler_id": "HND-99"})
    assert unknown.status_code == 404
    assert unknown.json() == {"detail": "No handler HND-99"}
    assert claim(client, "CLM-1003")["status"] == "waiting_for_sign_off"


def test_a_handler_must_be_allowed_to_sign_off(client):
    with closing(db.connect()) as connection:
        query = "SELECT record FROM handlers WHERE handler_id = 'HND-03'"
        handler = json.loads(connection.execute(query).fetchone()["record"])
        handler["can_approve_over_limit"] = False
        query = "UPDATE handlers SET record = ? WHERE handler_id = 'HND-03'"
        connection.execute(query, (json.dumps(handler),))
        connection.commit()
    approve(client, "CLM-1003", 3750.00)
    refused = post(client, "CLM-1003", "sign-off", {"handler_id": "HND-03"})
    assert refused.status_code == 403
    assert refused.json() == {
        "detail": "Priya Raman cannot sign off a payout over the limit."
    }
    assert claim(client, "CLM-1003")["payment"] is None


def test_decline_and_refer_decide_a_claim_without_a_payment(client):
    for claim_id, action, message in [
        ("CLM-1001", "decline", "Declined."),
        ("CLM-1002", "refer", "Referred to a handler."),
    ]:
        post(client, claim_id, "start")
        decided = post(client, claim_id, action, REASONS).json()
        assert decided["message"] == message
        assert decided["status"] == "decided"
        assert decided["decision"]["decision"] == action
        assert decided["decision"]["payout"] is None
        assert decided["decision"]["reason"] == REASONS["reason"]
        assert decided["decision"]["policy_section"] == "3. Trip Delay"
        assert decided["payment"] is None


def test_only_a_claim_in_progress_can_be_decided(client):
    approval = {"payout": 420.00, **REASONS}
    for action, body in [
        ("approve", approval),
        ("decline", REASONS),
        ("refer", REASONS),
    ]:
        response = post(client, "CLM-1001", action, body)
        assert response.status_code == 409
        assert response.json() == {"detail": "CLM-1001 is not in progress."}
    approve(client, "CLM-1001", 420.00)
    pay(client, "CLM-1001", 420.00)
    assert post(client, "CLM-1001", "decline", REASONS).status_code == 409


def test_an_approval_needs_a_payout_above_zero(client):
    post(client, "CLM-1001", "start")
    for payout in (0, -5):
        response = post(client, "CLM-1001", "approve", {"payout": payout, **REASONS})
        assert response.status_code == 422
    assert post(client, "CLM-1001", "approve", REASONS).status_code == 422


def test_a_payout_is_kept_to_the_cent(client):
    approved = approve(client, "CLM-1001", 419.999).json()
    assert approved["decision"]["payout"] == 420.0


def test_requeue_keeps_the_steps_until_the_next_start(client):
    post(client, "CLM-1001", "start")
    post(client, "CLM-1001", "steps", {"title": "Read claim CLM-1001", "detail": ""})
    requeued = post(client, "CLM-1001", "requeue").json()
    assert requeued["status"] == "waiting"
    assert requeued["message"] == "CLM-1001 is back in the queue."
    assert len(client.get("/api/claims/CLM-1001/steps").json()) == 1
    assert post(client, "CLM-1001", "requeue").status_code == 409
    post(client, "CLM-1001", "start")
    assert client.get("/api/claims/CLM-1001/steps").json() == []


def test_an_unpaid_approval_goes_when_the_claim_is_requeued(client):
    approve(client, "CLM-1001", 420.00)
    requeued = post(client, "CLM-1001", "requeue").json()
    assert requeued["status"] == "waiting"
    assert requeued["decision"] is None
    row = client.get("/api/claims").json()[0]
    assert (row["status"], row["decision"], row["payout"]) == ("waiting", None, None)
    assert pay(client, "CLM-1001", 420.00).status_code == 409


def test_a_finished_claim_cannot_be_requeued(client):
    approve(client, "CLM-1001", 420.00)
    pay(client, "CLM-1001", 420.00)
    assert post(client, "CLM-1001", "requeue").status_code == 409
    approve(client, "CLM-1003", 3750.00)
    assert post(client, "CLM-1003", "requeue").status_code == 409
