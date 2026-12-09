from conftest import builder_payload


def contact_payload(**over):
    p = {"kind": "contact", "contact": {"name": "Ari Tester", "email": "ari@example.com", "consent": True},
         "company": "Acme", "message": "We invoice two weeks after jobs finish and want to fix it."}
    p.update(over)
    return p


def test_contact_inquiry_is_stored_with_unique_reference(admin):
    refs = set()
    for _ in range(3):
        r = admin.post("/api/v1/inquiries/contact", json=contact_payload())
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["reference"].startswith("SQB-") and len(body["reference"]) == 15
        assert "We invoice two weeks" in body["brief_markdown"]
        refs.add(body["reference"])
    assert len(refs) == 3
    listed = admin.get("/api/v1/admin/inquiries").json()
    assert listed["total"] == 3 and {i["reference"] for i in listed["items"]} == refs


def test_contact_validation_errors_are_field_level(client):
    r = client.post("/api/v1/inquiries/contact", json=contact_payload(message="short", contact={"name": "A", "email": "nope", "consent": False}))
    assert r.status_code == 422
    fields = {e["field"] for e in r.json()["errors"]}
    assert {"message", "contact.name", "contact.email", "contact.consent"} <= fields


def test_honeypot_rejects(client):
    assert client.post("/api/v1/inquiries/contact", json=contact_payload(website="http://spam")).status_code == 400


def test_unknown_fields_rejected(client):
    assert client.post("/api/v1/inquiries/contact", json=contact_payload(is_admin=True)).status_code == 422


def test_rate_limit_per_network(client):
    for _ in range(3):
        assert client.post("/api/v1/inquiries/contact", json=contact_payload()).status_code == 201
    r = client.post("/api/v1/inquiries/contact", json=contact_payload())
    assert r.status_code == 429


def test_cross_origin_post_rejected(client):
    r = client.post("/api/v1/inquiries/contact", json=contact_payload(), headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


def test_builder_cross_area_brief_with_mcp(admin):
    r = admin.post("/api/v1/inquiries/project", json=builder_payload())
    assert r.status_code == 201, r.text
    md = r.json()["brief_markdown"]
    assert "Modules selected: 2 from 2 area(s)" in md and "Cross-area combination" in md
    assert "MCP server hosted in the client's environment" in md and "read, draft" in md
    assert "not a quotation" in md
    ref = r.json()["reference"]
    d = admin.get(f"/api/v1/admin/inquiries/{ref}").json()
    assert d["kind"] == "proposal" and d["mcp"]["mode"] == "client-hosted" and d["payload"]["selection"]["modules"]


def test_builder_rejects_unknown_module_and_empty_selection(client):
    p = builder_payload(selection={"modules": ["finance:does-not-exist"]})
    assert client.post("/api/v1/inquiries/project", json=p).status_code == 422
    p = builder_payload(selection={"modules": []})
    r = client.post("/api/v1/inquiries/project", json=p)
    assert r.status_code == 422 and "Choose a business line" in r.text


def test_mcp_write_requires_human_approval(client):
    p = builder_payload(mcp={"mode": "mcp-ready", "permissions": ["write"]})
    r = client.post("/api/v1/inquiries/project", json=p)
    assert r.status_code == 422 and "human approval" in r.text
    p["mcp"]["human_approval"] = "Any invoice change needs finance approval"
    assert client.post("/api/v1/briefs/preview", json=p).status_code == 200


def test_preview_and_pdf_store_nothing(admin):
    assert admin.post("/api/v1/briefs/preview", json=builder_payload()).status_code == 200
    pdf = admin.post("/api/v1/briefs/pdf", json=builder_payload())
    assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-"
    assert admin.get("/api/v1/admin/inquiries").json()["total"] == 0
