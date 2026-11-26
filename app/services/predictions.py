"""Orchestrates a household forecast: model -> bill -> threshold -> alert -> insights."""
from __future__ import annotations

from pathlib import Path

from app.extensions import db
from app.models import MeterReading, Prediction
from app.services import alerts, billing, forecasting, insights
from app.services.series import household_series
from app.services.training_jobs import active_run


def run_forecast(household) -> Prediction:
    run = active_run()
    if run is None:
        raise forecasting.ForecastError("No trained model is active yet. An administrator must train a model first.")

    history = household_series(household)
    result = forecasting.forecast_next(history, Path(run.artifact_dir), run.params)
    predicted = result["predicted_units"]

    plan = billing.plan_for_household(household)
    bill = billing.compute_bill(predicted, plan) if plan else {}
    level = insights.classify(predicted, household.threshold_units)
    notes = insights.build_insights(history, predicted, household.threshold_units, household.appliances.all())

    prediction = Prediction(
        household=household, model_run_id=run.id, variant=result["variant"],
        target_period=result["target_period"], predicted_units=predicted,
        estimated_bill=bill.get("total"), bill_breakdown=bill,
        threshold_units=household.threshold_units, alert_level=level, insights=notes,
        decomposition={**result["decomposition"], "history_months": result["history_months"],
                       "needs_for_hybrid": result["needs_for_hybrid"]},
    )
    db.session.add(prediction)
    db.session.flush()

    content = insights.alert_content(level, predicted, household.threshold_units, f"{result['target_period']:%b %Y}")
    key = f"forecast:{result['target_period']:%Y-%m}"
    if content:
        alerts.upsert(household, key, "forecast", level, content[0], content[1], prediction_id=prediction.id)
    else:
        alerts.clear(household, key)
    db.session.commit()
    return prediction


def actuals_for(household_id: int, periods) -> dict:
    rows = MeterReading.query.filter(
        MeterReading.household_id == household_id, MeterReading.period.in_(list(periods))
    ).all()
    return {r.period: r.units for r in rows}
