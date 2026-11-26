import io


def test_reading_crud_and_validation(user_client):
    c = user_client
    assert c.post("/api/readings", json={"period": "2024-13", "units": 10}).status_code == 422
    assert c.post("/api/readings", json={"period": "2024-01", "units": -1}).status_code == 422
    assert c.post("/api/readings", json={"period": "2999-01", "units": 10}).status_code == 422

    res = c.post("/api/readings", json={"period": "2024-01", "units": 180.5, "note": "Winter"})
    assert res.status_code == 201
    rid = res.json["item"]["id"]
    assert c.post("/api/readings", json={"period": "2024-01", "units": 1}).status_code == 409

    assert c.put(f"/api/readings/{rid}", json={"period": "2024-01", "units": 190}).json["item"]["units"] == 190
    listing = c.get("/api/readings?q=2024-01").json
    assert listing["meta"]["total"] == 1 and listing["years"] == [2024]
    assert c.get("/api/readings?year=2023").json["meta"]["total"] == 0
    assert c.delete(f"/api/readings/{rid}").status_code == 200
    assert c.get("/api/readings").json["meta"]["total"] == 0


def test_reading_import_upserts(user_client):
    csv = "Month,Units\n2024-01,120\n2024-02,130\n2024-02,130\n"
    res = user_client.post("/api/readings/import", data={"file": (io.BytesIO(csv.encode()), "r.csv")},
                           content_type="multipart/form-data")
    assert res.status_code == 200, res.json
    assert res.json["created"] == 2 and res.json["report"]["exact_duplicates_removed"] == 1
    csv2 = "Month,Units\n2024-02,150\n"
    res = user_client.post("/api/readings/import", data={"file": (io.BytesIO(csv2.encode()), "r.csv")},
                           content_type="multipart/form-data")
    assert res.json["updated"] == 1


def test_import_rejects_bad_files(user_client):
    res = user_client.post("/api/readings/import", data={"file": (io.BytesIO(b"x"), "evil.exe")},
                           content_type="multipart/form-data")
    assert res.status_code == 422


def test_appliances(user_client):
    c = user_client
    bad = c.post("/api/appliances", json={"name": "AC", "category": "cooling", "watts": 0, "quantity": 1,
                                          "hours_per_day": 30, "days_per_month": 30})
    assert bad.status_code == 422
    res = c.post("/api/appliances", json={"name": "AC", "category": "cooling", "watts": 1500, "quantity": 1,
                                          "hours_per_day": 6, "days_per_month": 30})
    assert res.json["item"]["monthly_kwh"] == 270.0
    assert c.get("/api/appliances").json["total_kwh"] == 270.0


def test_bill_estimate(user_client):
    res = user_client.post("/api/bill/estimate", json={"units": 201})
    bill = res.json["bill"]
    assert bill["band"].startswith("LT-I(B)(ii)")
    assert bill["energy_charge"] == round(200 * 5.10 + 1 * 7.70, 2)
    assert user_client.post("/api/bill/estimate", json={"units": "abc"}).status_code == 422


def test_households(user_client):
    c = user_client
    res = c.post("/api/households", json={"name": "Farm", "state": "Telangana", "threshold_units": 150})
    assert res.status_code == 201
    hid = res.json["item"]["id"]
    assert c.post("/api/households", json={"name": "Farm", "state": "TS", "threshold_units": 150}).status_code == 409
    assert c.post(f"/api/households/{hid}/select").status_code == 200
    assert c.delete(f"/api/households/{hid}").status_code == 200
    only = c.get("/api/households").json["items"][0]["id"]
    assert c.delete(f"/api/households/{only}").status_code == 409


def test_forecast_without_model_is_clear(user_client):
    res = user_client.post("/api/forecast")
    assert res.status_code == 422 and "No trained model" in res.json["error"]
