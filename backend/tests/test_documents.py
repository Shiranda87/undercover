def test_sections_of_each_document(client):
    manual = client.get("/api/documents/manual/sections").json()
    wording = client.get("/api/documents/wording/sections").json()
    assert [s["number"] for s in manual] == list(range(1, 15))
    assert [s["number"] for s in wording] == list(range(1, 13))
    assert manual[8] == {
        "document": "manual",
        "document_title": "Claims manual",
        "number": 9,
        "title": "Repeat claims",
    }
    assert wording[2]["title"] == "Trip Delay"


def test_read_section(client):
    section = client.get("/api/documents/manual/sections/10").json()
    assert section["title"] == "Meals without receipts"
    assert section["text"].startswith("## 10. Meals without receipts")
    assert "$35" in section["text"]
    assert "## 11." not in section["text"]


def test_unknown_document_or_section(client):
    assert client.get("/api/documents/brochure/sections").status_code == 422
    assert client.get("/api/documents/brochure/sections/1").status_code == 422
    assert client.get("/api/documents/manual/sections/99").status_code == 404


def test_search(client):
    results = client.get("/api/documents/search?query=Wild animals").json()
    assert [(r["document"], r["number"]) for r in results] == [("manual", 7)]
    assert any("Wild animals" in line for line in results[0]["lines"])
    assert client.get("/api/documents/search?query=zebra crossing").json() == []
    assert client.get("/api/documents/search?query= ").json() == []
