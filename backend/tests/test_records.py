from contextlib import closing

from backend import db, seed


def test_seed_prints_what_it_loaded(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "undercover.db"))
    seed.main()
    expected = "Seeded 25 claims, 50 policies, 49 customers and 3 handlers.\n"
    assert capsys.readouterr().out == expected


def test_seed_resets_a_claim(client):
    with closing(db.connect()) as connection:
        connection.execute("UPDATE claims SET status = 'decided'")
        connection.commit()
        seed.seed(connection)
    assert client.get("/api/claims/CLM-1001").json()["status"] == "waiting"


def test_the_queue_is_in_order_and_waiting(client):
    queue = client.get("/api/claims").json()
    assert [row["claim_id"] for row in queue] == [
        f"CLM-{number}" for number in range(1001, 1026)
    ]
    assert {row["status"] for row in queue} == {"waiting"}
    assert queue[0] == {
        "claim_id": "CLM-1001",
        "customer": "Maya Patel",
        "claim_type": "trip_delay",
        "summary": "Flight home canceled by the airline, rebooked the next morning",
        "amount_claimed": 420.0,
        "submitted_on": "2026-06-24",
        "status": "waiting",
        "decision": None,
        "payout": None,
        "paid": False,
    }


def test_a_claim_in_full(client):
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["story"].startswith("My flight home from Rome")
    assert len(claim["items"]) == 3
    assert len(claim["documents"]) == 4
    assert claim["amount_claimed"] == 420.0
    assert claim["status"] == "waiting"
    assert claim["decision"] is None
    assert claim["payment"] is None
    assert claim["sign_off"] is None


def test_a_policy_with_its_plan_limits(client):
    policy = client.get("/api/policies/POL-2001").json()
    assert policy["plan"] == "premium"
    assert policy["trip"]["returns_on"] == "2026-06-18"
    assert policy["limits"]["name"] == "UnderCover Premium"
    assert policy["limits"]["trip_delay_max"] == 800.0
    assert policy["limits"]["trip_delay_waiting_hours"] == 6


def test_a_customer_without_contact_details(client):
    customer = client.get("/api/customers/CUS-3001").json()
    assert set(customer) == {
        "customer_id",
        "name",
        "customer_since",
        "previous_claims",
    }
    assert customer["name"] == "Maya Patel"
    assert len(customer["previous_claims"]) == 1


def test_the_handlers(client):
    handlers = client.get("/api/handlers").json()
    assert [handler["name"] for handler in handlers] == [
        "Dana Whitfield",
        "Marcus Oyelaran",
        "Priya Raman",
    ]
    assert "email" not in handlers[0]


def test_the_policy_wording(client):
    wording = client.get("/api/policy-wording").json()["text"]
    assert wording.startswith("# UnderCover Travel Insurance: Policy Wording")


def test_unknown_records(client):
    for path, detail in [
        ("/api/claims/CLM-9999", "No claim CLM-9999"),
        ("/api/policies/POL-9999", "No policy POL-9999"),
        ("/api/customers/CUS-9999", "No customer CUS-9999"),
    ]:
        response = client.get(path)
        assert response.status_code == 404
        assert response.json() == {"detail": detail}


def test_only_the_queue_is_loaded(client):
    assert client.get("/api/claims/CLM-1901").status_code == 404
    assert client.get("/api/claims/CLM-1101").status_code == 404


def test_the_instructions(client):
    instructions = client.get("/api/instructions").json()["text"]
    assert instructions.startswith("# Instructions for the UnderCover Agent")
    assert "manual" not in instructions.lower()
