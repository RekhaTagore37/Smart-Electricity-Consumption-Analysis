from app.models import Household, MeterReading, User
from tests.conftest import login, make_user


def test_register_creates_user_and_household(client, app):
    res = client.post("/register", data={"name": "Asha", "email": "asha@example.com",
                                         "password": "abcd1234", "confirm_password": "abcd1234"})
    assert res.status_code == 302
    user = User.query.filter_by(email="asha@example.com").one()
    assert user.password_hash != "abcd1234"
    assert Household.query.filter_by(user_id=user.id).count() == 1


def test_register_validation(client, user):
    res = client.post("/register", data={"name": "A", "email": "bad", "password": "short", "confirm_password": "x"})
    assert res.status_code == 400
    res = client.post("/register", data={"name": "Dup", "email": "user@example.com",
                                         "password": "abcd1234", "confirm_password": "abcd1234"})
    assert b"already exists" in res.data


def test_login_logout(client, user):
    assert login(client, password="wrong").status_code == 400
    assert login(client).status_code == 302
    assert client.get("/dashboard").status_code == 200
    client.post("/logout")
    assert client.get("/dashboard").status_code == 302


def test_deactivated_user_cannot_login(client, user):
    user.active = False
    from app.extensions import db
    db.session.commit()
    assert login(client).status_code == 400


def test_open_redirect_blocked(client, user):
    res = client.post("/login?next=https://evil.example.com", data={"email": "user@example.com", "password": "secret123"})
    assert res.headers["Location"].endswith("/dashboard")


def test_api_requires_login(client):
    res = client.get("/api/readings", headers={"Accept": "application/json"})
    assert res.status_code in (302, 401)


def test_admin_routes_forbidden_for_users(user_client):
    assert user_client.get("/admin/").status_code == 403
    assert user_client.get("/api/admin/datasets").status_code == 403
    assert user_client.post("/api/admin/models", json={}).status_code == 403


def test_cannot_touch_other_users_readings(client, app, user):
    other = make_user("other@example.com", "secret123")
    hh = Household.query.filter_by(user_id=other.id).one()
    r = MeterReading(household=hh, period=__import__("datetime").date(2024, 1, 1), units=100)
    from app.extensions import db
    db.session.add(r)
    db.session.commit()
    login(client)
    assert client.put(f"/api/readings/{r.id}", json={"period": "2024-01", "units": 5}).status_code == 404
    assert client.delete(f"/api/readings/{r.id}").status_code == 404
