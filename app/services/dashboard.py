"""Aggregates the household dashboard view model."""
from __future__ import annotations

from app.models import Alert, MeterReading, Prediction
from app.services.predictions import actuals_for
from app.services.training_jobs import active_run


def dashboard_data(household) -> dict:
    readings = household.readings.order_by(MeterReading.period).all()
    latest_pred = household.predictions.order_by(Prediction.created_at.desc()).first()

    # Latest prediction per target month, for the actual-vs-predicted chart
    preds = household.predictions.order_by(Prediction.created_at).all()
    per_month = {p.target_period: p for p in preds}
    actuals = actuals_for(household.id, per_month.keys())

    last = readings[-1] if readings else None
    prev = readings[-2] if len(readings) > 1 else None
    recent = [r.units for r in readings[-12:]]
    alerts = household.alerts.order_by(Alert.created_at.desc()).limit(5).all()
    appliances = sorted(household.appliances.all(), key=lambda a: a.monthly_kwh, reverse=True)

    evaluated = [(p.predicted_units, actuals[m]) for m, p in per_month.items() if m in actuals]
    mae = sum(abs(p - a) for p, a in evaluated) / len(evaluated) if evaluated else None

    return {
        "household": household.to_dict(),
        "model_ready": active_run() is not None,
        "kpis": {
            "last_units": round(last.units, 1) if last else None,
            "last_label": last.period.strftime("%b %Y") if last else None,
            "change_pct": round((last.units - prev.units) / prev.units * 100, 1) if last and prev and prev.units else None,
            "avg_12": round(sum(recent) / len(recent), 1) if recent else None,
            "reading_count": len(readings),
            "forecast_mae": round(mae, 2) if mae is not None else None,
            "evaluated_count": len(evaluated),
        },
        "latest_prediction": latest_pred.to_dict(actuals.get(latest_pred.target_period)) if latest_pred else None,
        "chart": {
            "labels": [r.period.strftime("%b %y") for r in readings[-18:]],
            "actual": [round(r.units, 2) for r in readings[-18:]],
            "threshold": household.threshold_units,
            "forecast": [
                {"label": m.strftime("%b %y"), "value": round(p.predicted_units, 2)}
                for m, p in sorted(per_month.items())[-18:]
            ],
        },
        "alerts": [a.to_dict() for a in alerts],
        "appliances": [a.to_dict() for a in appliances[:6]],
        "appliance_total": round(sum(a.monthly_kwh for a in appliances), 1),
    }
