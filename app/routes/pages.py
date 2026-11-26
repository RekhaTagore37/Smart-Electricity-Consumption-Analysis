"""Server-rendered pages for signed-in users plus file downloads (PDF / CSV)."""
from datetime import date

from flask import Blueprint, Response, render_template
from flask_login import current_user, login_required

from app.models import APPLIANCE_CATEGORIES, Alert, Dataset, MeterReading, Prediction, TariffPlan
from app.services import reports
from app.services.dashboard import dashboard_data
from app.services.predictions import actuals_for
from app.services.training_jobs import active_run
from app.utils.http import current_household

pages_bp = Blueprint("pages", __name__)


@pages_bp.before_request
@login_required
def _require_login():
    pass


@pages_bp.get("/dashboard")
def dashboard():
    hh = current_household(required=False)
    data = dashboard_data(hh) if hh else None
    return render_template("pages/app/dashboard.html", data=data)


@pages_bp.get("/readings")
def readings():
    return render_template("pages/app/readings.html", today=date.today().strftime("%Y-%m"))


@pages_bp.get("/appliances")
def appliances():
    return render_template("pages/app/appliances.html", categories=APPLIANCE_CATEGORIES)


@pages_bp.get("/forecast")
def forecast():
    hh = current_household(required=False)
    run = active_run()
    count = hh.readings.count() if hh else 0
    params = run.params if run else {}
    return render_template("pages/app/forecast.html", run=run, reading_count=count, params=params)


@pages_bp.get("/history")
def history():
    return render_template("pages/app/history.html")


@pages_bp.get("/bill")
def bill():
    plans = TariffPlan.query.order_by(TariffPlan.is_default.desc(), TariffPlan.name).all()
    return render_template("pages/app/bill.html", plans=plans)


@pages_bp.get("/analytics")
def analytics():
    datasets = Dataset.query.order_by(Dataset.created_at.desc()).all()
    return render_template("pages/app/analytics.html", datasets=datasets)


@pages_bp.get("/alerts")
def alerts():
    return render_template("pages/app/alerts.html")


@pages_bp.get("/reports")
def reports_page():
    return render_template("pages/app/reports.html")


@pages_bp.get("/settings")
def settings():
    plans = TariffPlan.query.order_by(TariffPlan.name).all()
    return render_template("pages/app/settings.html", plans=plans)


# ---------------------------------------------------------------- downloads
def _file(content, mimetype, filename):
    return Response(content, mimetype=mimetype, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@pages_bp.get("/reports/household.pdf")
def household_pdf():
    hh = current_household()
    readings_ = hh.readings.order_by(MeterReading.period).all()
    preds = hh.predictions.order_by(Prediction.created_at.desc()).all()
    actuals = actuals_for(hh.id, {p.target_period for p in preds})
    pdf = reports.household_pdf(
        hh, readings_, preds, actuals, hh.appliances.all(), hh.alerts.order_by(Alert.created_at.desc()).all()
    )
    return _file(pdf, "application/pdf", f"energy-report-{hh.id}-{date.today():%Y%m%d}.pdf")


@pages_bp.get("/exports/readings.csv")
def readings_csv():
    hh = current_household()
    rows = [[r.period.strftime("%Y"), r.period.strftime("%m"), hh.state, r.units, r.source, r.note or ""]
            for r in hh.readings.order_by(MeterReading.period)]
    return _file(reports.to_csv(["Year", "Month", "State", "Units", "Source", "Note"], rows), "text/csv",
                 f"readings-{hh.id}.csv")


@pages_bp.get("/exports/predictions.csv")
def predictions_csv():
    hh = current_household()
    preds = hh.predictions.order_by(Prediction.created_at.desc()).all()
    actuals = actuals_for(hh.id, {p.target_period for p in preds})
    rows = [
        [p.created_at.strftime("%Y-%m-%d %H:%M"), p.target_period.strftime("%Y-%m"), p.variant,
         round(p.predicted_units, 2), actuals.get(p.target_period, ""), p.estimated_bill or "",
         p.threshold_units, p.alert_level]
        for p in preds
    ]
    header = ["Created", "Target month", "Model", "Predicted units", "Actual units", "Estimated bill (INR)",
              "Threshold", "Alert level"]
    return _file(reports.to_csv(header, rows), "text/csv", f"predictions-{hh.id}.csv")
