import pytest

PUBLIC = ["/", "/methodology", "/login", "/register", "/health"]
USER = ["/dashboard", "/readings", "/appliances", "/forecast", "/history", "/bill", "/analytics", "/alerts",
        "/reports", "/settings", "/exports/readings.csv", "/exports/predictions.csv", "/reports/household.pdf"]
ADMIN = ["/admin/", "/admin/datasets", "/admin/models", "/admin/tariffs", "/admin/users"]


@pytest.mark.parametrize("path", PUBLIC)
def test_public_pages(client, path):
    assert client.get(path).status_code == 200


@pytest.mark.parametrize("path", USER)
def test_user_pages(user_client, path):
    assert user_client.get(path).status_code == 200


@pytest.mark.parametrize("path", ADMIN + USER)
def test_admin_pages(admin_client, path):
    assert admin_client.get(path).status_code == 200


def test_404_page(client):
    res = client.get("/no-such-page")
    assert res.status_code == 404 and b"Error 404" in res.data


def test_tariff_admin_validation(admin_client):
    bad = {"name": "Gap", "state": "X", "bands": [{"name": "B", "slabs": [
        {"start_unit": 0, "end_unit": 50, "rate": 1}, {"start_unit": 60, "end_unit": None, "rate": 2}]}]}
    res = admin_client.post("/api/admin/tariffs", json=bad)
    assert res.status_code == 422 and "contiguous" in res.json["error"]
    good = {**bad, "bands": [{"name": "B", "slabs": [{"start_unit": 0, "end_unit": None, "rate": 2}]}]}
    assert admin_client.post("/api/admin/tariffs", json=good).status_code == 201
