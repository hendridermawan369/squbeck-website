from conftest import ADMIN_PASSWORD


def test_anonymous_cannot_reach_admin(client):
    for url in ["/api/v1/admin/inquiries", "/api/v1/admin/inquiries/SQB-2026-AAAAAA", "/api/v1/admin/inquiries.csv", "/api/v1/auth/me"]:
        assert client.get(url).status_code == 401, url
    assert client.patch("/api/v1/admin/inquiries/X", json={"status": "Won"}).status_code == 401
    r = client.get("/admin", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/admin/login"


def test_forged_cookie_rejected(client):
    client.cookies.set("sqb_admin", "eyJ1aWQiOjF9.forged.signature")
    assert client.get("/api/v1/admin/inquiries").status_code == 401


def test_wrong_password_and_lockout(client):
    for _ in range(4):
        assert client.post("/api/v1/auth/login", json={"email": "admin@test.local", "password": "wrong"}).status_code == 401
    r = client.post("/api/v1/auth/login", json={"email": "admin@test.local", "password": ADMIN_PASSWORD})
    assert r.status_code == 429


def test_session_cookie_flags(client):
    r = client.post("/api/v1/auth/login", json={"email": "admin@test.local", "password": ADMIN_PASSWORD})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie


def test_mutations_require_csrf(admin):
    ref = admin.post("/api/v1/inquiries/contact", json={"contact": {"name": "Ari", "email": "a@example.com", "consent": True},
                                                       "message": "Need help with monthly reporting automation."}).json()["reference"]
    token = admin.headers.pop("X-CSRF-Token")
    assert admin.patch(f"/api/v1/admin/inquiries/{ref}", json={"status": "Contacted"}).status_code == 403
    admin.headers["X-CSRF-Token"] = token
    assert admin.patch(f"/api/v1/admin/inquiries/{ref}", json={"status": "Contacted"}).json()["status"] == "Contacted"


def test_status_notes_search_filter_export(admin):
    a = admin.post("/api/v1/inquiries/contact", json={"contact": {"name": "Ari", "email": "a@example.com", "consent": True}, "company": "Northwind",
                                                     "message": "Need help with monthly reporting automation."}).json()["reference"]
    admin.post("/api/v1/inquiries/contact", json={"contact": {"name": "Bo", "email": "b@example.com", "consent": True}, "company": "=HYPERLINK(1)",
                                                 "message": "Our leave balances never match payroll."})
    assert admin.patch(f"/api/v1/admin/inquiries/{a}", json={"status": "Discovery"}).status_code == 200
    assert admin.patch(f"/api/v1/admin/inquiries/{a}", json={"status": "Bogus"}).status_code == 422
    assert admin.post(f"/api/v1/admin/inquiries/{a}/notes", json={"body": "Call booked"}).status_code == 201
    d = admin.get(f"/api/v1/admin/inquiries/{a}").json()
    assert d["notes"][0]["body"] == "Call booked" and any(h["action"] == "inquiry.status" for h in d["history"])
    assert admin.get("/api/v1/admin/inquiries", params={"q": "northwind"}).json()["total"] == 1
    assert admin.get("/api/v1/admin/inquiries", params={"status": "Discovery"}).json()["total"] == 1
    csv = admin.get("/api/v1/admin/inquiries.csv").text
    assert "Northwind" in csv and "'=HYPERLINK(1)" in csv  # formula injection neutralised


def test_security_headers_present(client):
    h = client.get("/").headers
    assert "default-src 'self'" in h["content-security-policy"] and h["x-frame-options"] == "DENY" and h["x-content-type-options"] == "nosniff"
