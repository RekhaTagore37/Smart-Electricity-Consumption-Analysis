def kinds(c):
    return sorted((a["kind"], a["level"]) for a in c.get("/api/alerts?per_page=50").json["items"])


def add(c, period, units):
    return c.post("/api/readings", json={"period": period, "units": units}).json["item"]["id"]


def test_usage_alerts_created_updated_and_cleared(user_client):
    c = user_client
    rid = add(c, "2025-01", 185)                       # 92.5 % of 200 -> approaching
    assert kinds(c) == [("usage", "approaching")]
    c.put(f"/api/readings/{rid}", json={"period": "2025-01", "units": 230})
    assert kinds(c) == [("usage", "exceeded")]         # same alert updated, not duplicated
    c.put(f"/api/readings/{rid}", json={"period": "2025-01", "units": 120})
    assert kinds(c) == []                              # condition gone -> alert cleared
    c.delete(f"/api/readings/{rid}")
    assert kinds(c) == []


def test_spike_alert(user_client):
    c = user_client
    for p in ("2025-01", "2025-02", "2025-03"):
        add(c, p, 100)
    add(c, "2025-04", 140)                             # 40 % above 3-month average
    assert ("spike", "approaching") in kinds(c)


def test_appliance_load_alert_and_limit_change(user_client):
    c = user_client
    res = c.post("/api/appliances", json={"name": "AC", "category": "cooling", "watts": 1500, "quantity": 1,
                                          "hours_per_day": 6, "days_per_month": 30})  # 270 kWh
    assert kinds(c) == [("appliance", "exceeded")]
    hh = c.get("/api/households").json["items"][0]
    c.put(f"/api/households/{hh['id']}", json={**hh, "threshold_units": 500})
    assert kinds(c) == []                              # re-evaluated against the new limit
    c.delete(f"/api/appliances/{res.json['item']['id']}")
    assert kinds(c) == []


def test_alert_kind_filter(user_client):
    add(user_client, "2025-01", 250)
    assert user_client.get("/api/alerts?kind=usage").json["meta"]["total"] == 1
    assert user_client.get("/api/alerts?kind=spike").json["meta"]["total"] == 0
