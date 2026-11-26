import numpy as np
import pandas as pd

from app.extensions import db
from app.models import Alert, Household, ModelRun, Prediction
from app.services import preprocessing, training_jobs
from app.services.decomposition import mceemdan, select_components, shannon_entropy
from app.services.forecasting import DEFAULT_PARAMS, regression_metrics
from tests.conftest import add_readings, csv_bytes, seasonal_frame

FAST = {**DEFAULT_PARAMS, "epochs": 15, "patience": 5, "trials": 6, "hidden_units": 16, "lookback": 24}


def test_decomposition_reconstructs_signal():
    t = np.arange(60)
    x = 100 + 30 * np.sin(2 * np.pi * t / 12) + 0.5 * t
    d = mceemdan(x, trials=8)
    assert np.allclose(d.imfs.sum(axis=0) + d.residue, x)
    sel = select_components(d, n_imfs=2)
    assert sel["series"].shape == (3, 60)
    assert sel["report"][-1]["component"] == "Residue"


def test_shannon_entropy_orders_complexity():
    rng = np.random.default_rng(1)
    assert shannon_entropy(np.ones(50)) == 0.0
    assert shannon_entropy(rng.normal(size=500)) > shannon_entropy(np.r_[np.zeros(450), np.ones(50)])


def test_metrics():
    m = regression_metrics(np.array([100, 200]), np.array([110, 190]))
    assert m["MAE"] == 10 and m["RMSE"] == 10 and m["MAPE"] == 7.5


def test_preprocessing_report():
    df = pd.DataFrame({"Year": [2024, 2024, 2024, 2024, 2024], "Month": ["Jan", "Jan", "Mar", "xx", "Apr"],
                       "State": ["A", "A", "A", "A", "A"], "Units": [10, 10, 30, 5, -4]})
    clean, report = preprocessing.clean(df, preprocessing.detect_mapping(list(df.columns)))
    assert report["exact_duplicates_removed"] == 1
    assert report["invalid_dates_removed"] == 1
    assert report["negative_units_removed"] == 1
    assert report["months_imputed"] == 1  # February interpolated
    feb = clean[clean["period"] == "2024-02-01"]["units"].item()
    assert feb == 20


def test_daily_data_aggregated_to_monthly():
    dates = pd.date_range("2024-01-01", "2024-02-29", freq="D")
    df = pd.DataFrame({"Date": dates.strftime("%Y-%m-%d"), "State": "X", "kWh": 2.0})
    clean, report = preprocessing.clean(df, preprocessing.detect_mapping(list(df.columns)))
    assert "sub-monthly" in report["frequency"]
    assert clean["units"].tolist() == [62.0, 58.0]


def test_end_to_end_train_and_forecast(app, admin_client):
    c = admin_client
    up = c.post("/api/admin/datasets/inspect", data={"file": (csv_bytes(seasonal_frame()), "states.csv")},
                content_type="multipart/form-data")
    assert up.status_code == 200, up.json
    assert up.json["suggested_mapping"]["units"] == "Energy units"
    imp = c.post("/api/admin/datasets", json={"token": up.json["token"], "filename": "states.csv",
                                              "name": "Fixture states", "mapping": up.json["suggested_mapping"]})
    assert imp.status_code == 201, imp.json
    ds_id = imp.json["item"]["id"]
    assert c.get(f"/api/analytics?dataset_id={ds_id}").json["summary"]["kpis"]["regions"] == 3

    hh = Household.query.first()
    add_readings(hh, 14)

    run = ModelRun(params=FAST, dataset_ids=[ds_id], include_households=True)
    db.session.add(run)
    db.session.commit()
    training_jobs._execute(app, run.id)  # synchronous for the test
    db.session.refresh(run)
    assert run.status == "completed", run.error
    assert run.is_active
    for variant in ("ceemdan_se_lstm", "lstm", "persistence", "seasonal_naive"):
        assert run.metrics[variant]["n"] > 0 and run.metrics[variant]["MAE"] is not None
    assert run.entropy_report and run.test_samples["series"]

    res = c.post("/api/forecast")
    assert res.status_code == 201, res.json
    item = res.json["item"]
    assert item["variant"] == "ceemdan_se_lstm"
    assert item["predicted_units"] >= 0 and item["estimated_bill"] is not None
    assert item["decomposition"]["report"][-1]["component"] == "Residue"
    pred = db.session.get(Prediction, item["id"])
    assert (Alert.query.count() > 0) == (pred.alert_level != "safe")

    pdf = c.get("/reports/household.pdf")
    assert pdf.status_code == 200 and pdf.data[:4] == b"%PDF"
