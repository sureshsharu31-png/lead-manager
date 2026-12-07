import pytest
from app.ratelimit import MAX_FAILURES, WINDOW_SECONDS, LoginLimiter
from app import create_app

VALID_LEAD = {
    "name": "Asha Rao", "email": "asha@example.com", "phone": "+91 98765 43210",
    "company": "Acme", "source": "Website", "status": "New",
}


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "SECRET_KEY": "test", "DATABASE_PATH": str(tmp_path / "t.db")})


@pytest.fixture
def client(app):
    return app.test_client()


def signup(client, email="user@example.com", password="password123"):
    return client.post("/api/auth/signup", json={"email": email, "password": password})


@pytest.fixture
def authed(client):
    assert signup(client).status_code == 201
    return client


def make_lead(client, **overrides):
    res = client.post("/api/leads", json={**VALID_LEAD, **overrides})
    assert res.status_code == 201, res.get_json()
    return res.get_json()


# ---------- auth ----------

def test_signup_login_logout_flow(client):
    assert signup(client).status_code == 201
    assert client.get("/api/auth/me").get_json()["user"]["email"] == "user@example.com"
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    ok = client.post("/api/auth/login", json={"email": "USER@example.com", "password": "password123"})
    assert ok.status_code == 200


def test_signup_validation_and_duplicates(client):
    bad = client.post("/api/auth/signup", json={"email": "nope", "password": "short"})
    assert bad.status_code == 422
    assert set(bad.get_json()["error"]["fields"]) == {"email", "password"}
    assert signup(client).status_code == 201
    assert signup(client, email="User@Example.com").status_code == 409


def test_login_wrong_password_is_generic_401(client):
    signup(client)
    client.post("/api/auth/logout")
    wrong = client.post("/api/auth/login", json={"email": "user@example.com", "password": "nope-nope"})
    unknown = client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "nope-nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.get_json() == unknown.get_json()


def test_leads_require_auth(client):
    assert client.get("/api/leads").status_code == 401
    assert client.post("/api/leads", json=VALID_LEAD).status_code == 401


# ---------- create / validation ----------

def test_create_and_get_lead(authed):
    lead = make_lead(authed)
    assert lead["name"] == "Asha Rao" and lead["status"] == "New"
    assert authed.get(f"/api/leads/{lead['id']}").get_json()["email"] == "asha@example.com"


def test_status_defaults_to_new(authed):
    body = {k: v for k, v in VALID_LEAD.items() if k != "status"}
    assert authed.post("/api/leads", json=body).get_json()["status"] == "New"


@pytest.mark.parametrize("override, field", [
    ({"name": "  "}, "name"),
    ({"email": "not-an-email"}, "email"),
    ({"email": ""}, "email"),
    ({"phone": "abc"}, "phone"),
    ({"source": "Smoke signals"}, "source"),
    ({"status": "Won"}, "status"),
    ({"name": "x" * 101}, "name"),
])
def test_invalid_lead_rejected(authed, override, field):
    res = authed.post("/api/leads", json={**VALID_LEAD, **override})
    assert res.status_code == 422
    assert field in res.get_json()["error"]["fields"]


def test_non_object_and_malformed_json_rejected(authed):
    assert authed.post("/api/leads", json=[1, 2]).status_code == 400
    res = authed.post("/api/leads", data="{oops", content_type="application/json")
    assert res.status_code == 400


def test_phone_and_company_optional(authed):
    res = authed.post("/api/leads", json={"name": "A", "email": "a@b.co", "source": "Other"})
    assert res.status_code == 201


# ---------- update / delete ----------

def test_update_changes_status(authed):
    lead = make_lead(authed)
    res = authed.put(f"/api/leads/{lead['id']}", json={**VALID_LEAD, "status": "Qualified"})
    assert res.status_code == 200 and res.get_json()["status"] == "Qualified"


def test_update_validates(authed):
    lead = make_lead(authed)
    assert authed.put(f"/api/leads/{lead['id']}", json={**VALID_LEAD, "email": "bad"}).status_code == 422


def test_delete_then_404(authed):
    lead = make_lead(authed)
    assert authed.delete(f"/api/leads/{lead['id']}").status_code == 204
    assert authed.get(f"/api/leads/{lead['id']}").status_code == 404
    assert authed.delete(f"/api/leads/{lead['id']}").status_code == 404


# ---------- isolation ----------

def test_users_cannot_touch_each_others_leads(app):
    a, b = app.test_client(), app.test_client()
    signup(a, "a@example.com")
    signup(b, "b@example.com")
    lead = make_lead(a)
    assert b.get("/api/leads").get_json()["total"] == 0
    assert b.get(f"/api/leads/{lead['id']}").status_code == 404
    assert b.put(f"/api/leads/{lead['id']}", json=VALID_LEAD).status_code == 404
    assert b.delete(f"/api/leads/{lead['id']}").status_code == 404
    assert a.get(f"/api/leads/{lead['id']}").status_code == 200


# ---------- list: search, filter, sort, pagination ----------

def test_search_and_status_filter(authed):
    make_lead(authed, name="Alice Smith", email="alice@x.com", status="New")
    make_lead(authed, name="Bob Jones", email="bob@x.com", company="Globex", status="Lost")
    make_lead(authed, name="Alicia Keys", email="ak@x.com", status="Lost")

    names = lambda r: sorted(i["name"] for i in r.get_json()["items"])
    assert names(authed.get("/api/leads?q=ali")) == ["Alice Smith", "Alicia Keys"]
    assert names(authed.get("/api/leads?status=Lost")) == ["Alicia Keys", "Bob Jones"]
    assert names(authed.get("/api/leads?q=ali&status=Lost")) == ["Alicia Keys"]
    assert names(authed.get("/api/leads?q=globex")) == ["Bob Jones"]


def test_search_treats_wildcards_literally(authed):
    make_lead(authed, name="Plain Name")
    make_lead(authed, name="100% Real")
    items = authed.get("/api/leads?q=%25").get_json()["items"]
    assert [i["name"] for i in items] == ["100% Real"]


def test_sorting(authed):
    for n in ("Charlie", "alpha", "Bravo"):
        make_lead(authed, name=n)
    asc = [i["name"] for i in authed.get("/api/leads?sort=name&order=asc").get_json()["items"]]
    assert asc == ["alpha", "Bravo", "Charlie"]
    desc = [i["name"] for i in authed.get("/api/leads?sort=name&order=desc").get_json()["items"]]
    assert desc == ["Charlie", "Bravo", "alpha"]


def test_pagination(authed):
    for i in range(25):
        make_lead(authed, name=f"Lead {i:02d}")
    p1 = authed.get("/api/leads?sort=name&order=asc&per_page=10&page=1").get_json()
    p3 = authed.get("/api/leads?sort=name&order=asc&per_page=10&page=3").get_json()
    assert (p1["total"], p1["pages"], len(p1["items"])) == (25, 3, 10)
    assert len(p3["items"]) == 5 and p3["items"][-1]["name"] == "Lead 24"
    # out-of-range page clamps to the last page rather than returning nothing
    assert authed.get("/api/leads?per_page=10&page=99").get_json()["page"] == 3


@pytest.mark.parametrize("qs", ["sort=password", "order=sideways", "status=Won", "page=abc", "per_page=x"])
def test_bad_query_params_rejected(authed, qs):
    assert authed.get(f"/api/leads?{qs}").status_code == 400


def test_sql_injection_attempt_is_harmless(authed):
    make_lead(authed)
    res = authed.get("/api/leads?q=' OR 1=1 --")
    assert res.status_code == 200 and res.get_json()["total"] == 0


# ---------- stats / meta / misc ----------

def test_stats_counts_per_status(authed):
    make_lead(authed, status="New")
    make_lead(authed, status="New")
    make_lead(authed, status="Lost")
    stats = authed.get("/api/leads/stats").get_json()
    assert stats == {"total": 3, "by_status": {"New": 2, "Contacted": 0, "Qualified": 0, "Lost": 1}}


def test_meta_is_public(client):
    body = client.get("/api/meta").get_json()
    assert "New" in body["statuses"] and "Website" in body["sources"]


def test_unknown_route_returns_json_404(client):
    res = client.get("/api/nope")
    assert res.status_code == 404 and "error" in res.get_json()
def _login(client, password, email="user@example.com"):
    return client.post(
        "/api/auth/login",
        json={"email": email, "password": password}
    )


def test_login_is_blocked_after_five_failures(client):
    signup(client)

    for _ in range(5):
        assert _login(client, "wrong-password").status_code == 401

    assert _login(client, "password123").status_code == 429


def test_successful_login_resets_the_failure_count(client):
    signup(client)

    for _ in range(4):
        _login(client, "wrong-password")

    assert _login(client, "password123").status_code == 200
    assert _login(client, "wrong-password").status_code == 401


def test_block_expires_after_the_window():
    now = [0.0]
    limiter = LoginLimiter(clock=lambda: now[0])
    key = ("ip", "a@b.com")

    for _ in range(MAX_FAILURES):
        limiter.record_failure(key)

    assert limiter.blocked(key)

    now[0] = WINDOW_SECONDS + 1

    assert not limiter.blocked(key)