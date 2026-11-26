"""JSON API for signed-in users. All household-scoped objects are ownership-checked."""
from flask import Blueprint, abort, current_app, jsonify, request, session
from flask_login import current_user, login_required
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import (APPLIANCE_CATEGORIES, Alert, Appliance, Dataset, Household, MeterReading, Prediction,
                        TariffPlan)
from app.services import alerts, analytics, billing, datasets
from app.services.dashboard import dashboard_data
from app.services.forecasting import ForecastError
from app.services.predictions import actuals_for, run_forecast
from app.services.preprocessing import DatasetError
from app.utils import validators as v
from app.utils.http import current_household, json_error, owned_or_404, paginate, payload

api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.before_request
@login_required
def _require_login():
    pass


@api_bp.errorhandler(v.ValidationError)
def _validation_error(exc):
    return json_error(str(exc), 422, exc.field)


@api_bp.errorhandler(billing.TariffError)
@api_bp.errorhandler(ForecastError)
@api_bp.errorhandler(DatasetError)
def _domain_error(exc):
    return json_error(str(exc), 422)


# ---------------------------------------------------------------- dashboard
@api_bp.get("/dashboard")
def dashboard():
    return jsonify(ok=True, data=dashboard_data(current_household()))


# ---------------------------------------------------------------- readings
@api_bp.get("/readings")
def list_readings():
    hh = current_household()
    q = MeterReading.query.filter_by(household_id=hh.id)
    year = request.args.get("year", type=int)
    if year:
        q = q.filter(db.extract("year", MeterReading.period) == year)
    source = request.args.get("source")
    if source in {"manual", "import"}:
        q = q.filter_by(source=source)
    search = (request.args.get("q") or "").strip()
    if search:
        q = q.filter(or_(MeterReading.note.ilike(f"%{search}%"),
                         db.func.strftime("%Y-%m", MeterReading.period).like(f"%{search}%")))
    order = MeterReading.period.asc() if request.args.get("sort") == "asc" else MeterReading.period.desc()
    page, meta = paginate(q.order_by(order), default_per_page=12)
    years = sorted({r.period.year for r in hh.readings}, reverse=True)
    return jsonify(ok=True, items=[r.to_dict() for r in page.items], meta=meta, years=years)


def _reading_fields(data):
    return {
        "period": v.period(data),
        "units": v.number(data, "units", "Units", 0, 100_000),
        "note": v.text(data, "note", "Note", 0, 255, required=False),
    }


@api_bp.post("/readings")
def create_reading():
    hh = current_household()
    fields = _reading_fields(payload())
    if MeterReading.query.filter_by(household_id=hh.id, period=fields["period"]).first():
        return json_error(f"A reading for {fields['period']:%b %Y} already exists. Edit it instead.", 409, "period")
    reading = MeterReading(household=hh, source="manual", **fields)
    db.session.add(reading)
    db.session.flush()
    alerts.evaluate_latest_reading(hh)
    db.session.commit()
    return jsonify(ok=True, item=reading.to_dict(), message="Reading added."), 201


@api_bp.put("/readings/<int:reading_id>")
def update_reading(reading_id):
    reading = owned_or_404(MeterReading, reading_id)
    fields = _reading_fields(payload())
    clash = MeterReading.query.filter(MeterReading.household_id == reading.household_id,
                                      MeterReading.period == fields["period"], MeterReading.id != reading.id).first()
    if clash:
        return json_error(f"A reading for {fields['period']:%b %Y} already exists.", 409, "period")
    alerts.clear_month(reading.household, reading.period)
    for k, val in fields.items():
        setattr(reading, k, val)
    db.session.flush()
    alerts.evaluate_latest_reading(reading.household)
    db.session.commit()
    return jsonify(ok=True, item=reading.to_dict(), message="Reading updated.")


@api_bp.delete("/readings/<int:reading_id>")
def delete_reading(reading_id):
    reading = owned_or_404(MeterReading, reading_id)
    hh = reading.household
    alerts.clear_month(hh, reading.period)
    db.session.delete(reading)
    db.session.flush()
    alerts.evaluate_latest_reading(hh)
    db.session.commit()
    return jsonify(ok=True, message="Reading deleted.")


@api_bp.post("/readings/import")
def import_readings():
    hh = current_household()
    result = datasets.import_readings(hh, request.files.get("file"))
    alerts.evaluate_latest_reading(hh)
    db.session.commit()
    return jsonify(ok=True, **result,
                   message=f"Imported {result['created']} new and updated {result['updated']} existing months.")


# ---------------------------------------------------------------- appliances
def _appliance_fields(data):
    return {
        "name": v.text(data, "name", "Name", 2, 80),
        "category": v.choice(data, "category", "Category", APPLIANCE_CATEGORIES, "other"),
        "watts": v.number(data, "watts", "Power rating (W)", 1, 10_000),
        "quantity": v.number(data, "quantity", "Quantity", 1, 50, integer=True),
        "hours_per_day": v.number(data, "hours_per_day", "Hours per day", 0, 24),
        "days_per_month": v.number(data, "days_per_month", "Days per month", 0, 31, integer=True),
    }


@api_bp.get("/appliances")
def list_appliances():
    hh = current_household()
    q = Appliance.query.filter_by(household_id=hh.id)
    if request.args.get("category") in APPLIANCE_CATEGORIES:
        q = q.filter_by(category=request.args["category"])
    search = (request.args.get("q") or "").strip()
    if search:
        q = q.filter(Appliance.name.ilike(f"%{search}%"))
    items = sorted((a.to_dict() for a in q.all()), key=lambda a: a["monthly_kwh"], reverse=True)
    total = round(sum(a["monthly_kwh"] for a in items), 2)
    return jsonify(ok=True, items=items, total_kwh=total)


@api_bp.post("/appliances")
def create_appliance():
    appliance = Appliance(household=current_household(), **_appliance_fields(payload()))
    db.session.add(appliance)
    db.session.flush()
    alerts.evaluate_appliances(appliance.household)
    db.session.commit()
    return jsonify(ok=True, item=appliance.to_dict(), message="Appliance added."), 201


@api_bp.put("/appliances/<int:appliance_id>")
def update_appliance(appliance_id):
    appliance = owned_or_404(Appliance, appliance_id)
    for k, val in _appliance_fields(payload()).items():
        setattr(appliance, k, val)
    db.session.flush()
    alerts.evaluate_appliances(appliance.household)
    db.session.commit()
    return jsonify(ok=True, item=appliance.to_dict(), message="Appliance updated.")


@api_bp.delete("/appliances/<int:appliance_id>")
def delete_appliance(appliance_id):
    appliance = owned_or_404(Appliance, appliance_id)
    hh = appliance.household
    db.session.delete(appliance)
    db.session.flush()
    alerts.evaluate_appliances(hh)
    db.session.commit()
    return jsonify(ok=True, message="Appliance removed.")


# ---------------------------------------------------------------- forecasting
@api_bp.post("/forecast")
def forecast():
    prediction = run_forecast(current_household())
    actual = actuals_for(prediction.household_id, [prediction.target_period]).get(prediction.target_period)
    return jsonify(ok=True, item=prediction.to_dict(actual), message="Forecast generated."), 201


@api_bp.get("/predictions")
def list_predictions():
    hh = current_household()
    q = Prediction.query.filter_by(household_id=hh.id)
    level = request.args.get("level")
    if level in {"safe", "approaching", "exceeded"}:
        q = q.filter_by(alert_level=level)
    search = (request.args.get("q") or "").strip()
    if search:
        q = q.filter(db.func.strftime("%Y-%m", Prediction.target_period).like(f"%{search}%"))
    page, meta = paginate(q.order_by(Prediction.created_at.desc()), default_per_page=10)
    actuals = actuals_for(hh.id, {p.target_period for p in page.items})
    return jsonify(ok=True, items=[p.to_dict(actuals.get(p.target_period)) for p in page.items], meta=meta)


@api_bp.delete("/predictions/<int:prediction_id>")
def delete_prediction(prediction_id):
    db.session.delete(owned_or_404(Prediction, prediction_id))
    db.session.commit()
    return jsonify(ok=True, message="Prediction removed from history.")


# ---------------------------------------------------------------- bill
@api_bp.post("/bill/estimate")
def estimate_bill():
    data = payload()
    units = v.number(data, "units", "Units", 0, 100_000)
    plan_id = data.get("plan_id")
    plan = db.session.get(TariffPlan, int(plan_id)) if str(plan_id or "").isdigit() else billing.default_plan()
    if plan is None:
        return json_error("Tariff plan not found.", 404)
    return jsonify(ok=True, bill=billing.compute_bill(units, plan))


# ---------------------------------------------------------------- analytics
@api_bp.get("/analytics")
def analytics_data():
    dataset_id = request.args.get("dataset_id", type=int)
    dataset = db.session.get(Dataset, dataset_id) if dataset_id else None
    if dataset is None:
        return json_error("Choose a dataset.", 404)
    regions = [r for r in request.args.getlist("region") if r]
    year_from = request.args.get("year_from", type=int)
    year_to = request.args.get("year_to", type=int)
    if year_from and year_to and year_from > year_to:
        return json_error("'From' year must not be after 'To' year.", 422)
    df = analytics.load_frame(dataset.id, regions, year_from, year_to)
    return jsonify(ok=True, dataset=dataset.to_dict(), regions=analytics.regions_of(dataset.id),
                   summary=analytics.summarize(df))


# ---------------------------------------------------------------- alerts
def _alerts_query():
    return Alert.query.join(Household).filter(Household.user_id == current_user.id)


@api_bp.get("/alerts")
def list_alerts():
    q = _alerts_query()
    status = request.args.get("status")
    if status == "unread":
        q = q.filter(Alert.is_read.is_(False))
    elif status == "read":
        q = q.filter(Alert.is_read.is_(True))
    if request.args.get("level") in {"approaching", "exceeded"}:
        q = q.filter(Alert.level == request.args["level"])
    if request.args.get("kind") in {"forecast", "usage", "spike", "appliance"}:
        q = q.filter(Alert.kind == request.args["kind"])
    page, meta = paginate(q.order_by(Alert.created_at.desc()), default_per_page=10)
    unread = _alerts_query().filter(Alert.is_read.is_(False)).count()
    return jsonify(ok=True, items=[a.to_dict() for a in page.items], meta=meta, unread=unread)


@api_bp.patch("/alerts/<int:alert_id>")
def update_alert(alert_id):
    alert = owned_or_404(Alert, alert_id)
    alert.is_read = bool(payload().get("is_read", True))
    db.session.commit()
    return jsonify(ok=True, item=alert.to_dict())


@api_bp.post("/alerts/read-all")
def read_all_alerts():
    ids = [a.id for a in _alerts_query().filter(Alert.is_read.is_(False))]
    if ids:
        Alert.query.filter(Alert.id.in_(ids)).update({"is_read": True}, synchronize_session=False)
        db.session.commit()
    return jsonify(ok=True, message=f"Marked {len(ids)} alert(s) as read.")


@api_bp.delete("/alerts/<int:alert_id>")
def delete_alert(alert_id):
    db.session.delete(owned_or_404(Alert, alert_id))
    db.session.commit()
    return jsonify(ok=True, message="Alert dismissed.")


# ---------------------------------------------------------------- households & account
def _household_fields(data):
    plan_id = data.get("tariff_plan_id")
    plan = None
    if plan_id not in (None, ""):
        plan = db.session.get(TariffPlan, v.number(data, "tariff_plan_id", "Tariff plan", integer=True))
        if plan is None:
            raise v.ValidationError("Choose a valid tariff plan.", "tariff_plan_id")
    return {
        "name": v.text(data, "name", "Household name", 2, 120),
        "state": v.text(data, "state", "State", 2, 80),
        "connection_number": v.text(data, "connection_number", "Connection number", 0, 60, required=False),
        "threshold_units": v.number(data, "threshold_units", "Threshold", 1, 10_000),
        "tariff_plan_id": plan.id if plan else None,
    }


def _owned_household(hid):
    hh = Household.query.filter_by(id=hid, user_id=current_user.id).first()
    if hh is None:
        abort(404)
    return hh


@api_bp.get("/households")
def list_households():
    return jsonify(ok=True, items=[h.to_dict() for h in current_user.households.order_by(Household.name)],
                   current_id=session.get("household_id"))


@api_bp.post("/households")
def create_household():
    hh = Household(user_id=current_user.id, **_household_fields(payload()))
    db.session.add(hh)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return json_error("You already have a household with this name.", 409, "name")
    session["household_id"] = hh.id
    return jsonify(ok=True, item=hh.to_dict(), message="Household created."), 201


@api_bp.put("/households/<int:hid>")
def update_household(hid):
    hh = _owned_household(hid)
    for k, val in _household_fields(payload()).items():
        setattr(hh, k, val)
    alerts.refresh_household(hh)  # the limit may have changed
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return json_error("You already have a household with this name.", 409, "name")
    return jsonify(ok=True, item=hh.to_dict(), message="Household saved.")


@api_bp.delete("/households/<int:hid>")
def delete_household(hid):
    hh = _owned_household(hid)
    if current_user.households.count() <= 1:
        return json_error("You need at least one household.", 409)
    db.session.delete(hh)
    db.session.commit()
    session.pop("household_id", None)
    return jsonify(ok=True, message="Household deleted.")


@api_bp.post("/households/<int:hid>/select")
def select_household(hid):
    session["household_id"] = _owned_household(hid).id
    return jsonify(ok=True)


@api_bp.put("/account")
def update_account():
    data = payload()
    current_user.name = v.text(data, "name", "Full name", 2, 120)
    if data.get("new_password"):
        if not current_user.check_password(data.get("current_password") or ""):
            raise v.ValidationError("Current password is incorrect.", "current_password")
        current_user.set_password(v.password(data, "new_password"))
    db.session.commit()
    return jsonify(ok=True, message="Account updated.")


@api_bp.get("/meta")
def meta():
    return jsonify(ok=True, warning_ratio=current_app.config["WARNING_RATIO"],
                   categories=APPLIANCE_CATEGORIES)
