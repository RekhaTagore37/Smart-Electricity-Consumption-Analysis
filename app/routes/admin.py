"""Administrator pages and JSON API: datasets, model training, tariffs and users."""
import shutil
from pathlib import Path

from flask import Blueprint, Response, abort, jsonify, render_template, request
from flask_login import current_user, login_required

from app.extensions import db
from app.models import (RUN_QUEUED, RUN_RUNNING, ROLE_ADMIN, ROLE_USER, Dataset, DatasetRecord, Household,
                        MeterReading, ModelRun, Prediction, TariffPlan, User)
from app.services import billing, datasets, forecasting, reports, training_jobs
from app.services.preprocessing import DatasetError
from app.utils import validators as v
from app.utils.http import admin_required, json_error, paginate, payload

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")
admin_api_bp = Blueprint("admin_api", __name__, url_prefix="/api/admin")


@admin_bp.before_request
@admin_api_bp.before_request
@login_required
@admin_required
def _require_admin():
    pass


@admin_api_bp.errorhandler(v.ValidationError)
def _validation_error(exc):
    return json_error(str(exc), 422, exc.field)


@admin_api_bp.errorhandler(DatasetError)
@admin_api_bp.errorhandler(billing.TariffError)
@admin_api_bp.errorhandler(forecasting.ForecastError)
@admin_api_bp.errorhandler(training_jobs.TrainingBusy)
def _domain_error(exc):
    return json_error(str(exc), 422)


# ================================================================ pages
@admin_bp.get("/")
def overview():
    stats = {
        "users": User.query.count(),
        "households": Household.query.count(),
        "readings": MeterReading.query.count(),
        "datasets": Dataset.query.count(),
        "records": DatasetRecord.query.count(),
        "predictions": Prediction.query.count(),
        "runs": ModelRun.query.count(),
    }
    active = training_jobs.active_run()
    recent_runs = ModelRun.query.order_by(ModelRun.created_at.desc()).limit(5).all()
    recent_users = User.query.order_by(User.created_at.desc()).limit(5).all()
    return render_template("pages/admin/overview.html", stats=stats, active=active,
                           recent_runs=recent_runs, recent_users=recent_users)


@admin_bp.get("/datasets")
def datasets_page():
    return render_template("pages/admin/datasets.html")


@admin_bp.get("/datasets/<int:dataset_id>")
def dataset_detail(dataset_id):
    dataset = db.get_or_404(Dataset, dataset_id)
    return render_template("pages/admin/dataset_detail.html", dataset=dataset)


@admin_bp.get("/models")
def models_page():
    all_datasets = Dataset.query.order_by(Dataset.name).all()
    return render_template("pages/admin/models.html", datasets=all_datasets, defaults=forecasting.DEFAULT_PARAMS,
                           limits=forecasting.PARAM_LIMITS)


@admin_bp.get("/models/<int:run_id>")
def model_detail(run_id):
    run = db.get_or_404(ModelRun, run_id)
    return render_template("pages/admin/model_detail.html", run=run)


@admin_bp.get("/tariffs")
def tariffs_page():
    return render_template("pages/admin/tariffs.html")


@admin_bp.get("/users")
def users_page():
    return render_template("pages/admin/users.html")


# ================================================================ datasets API
@admin_api_bp.get("/datasets")
def list_datasets():
    q = Dataset.query
    search = (request.args.get("q") or "").strip()
    if search:
        q = q.filter(Dataset.name.ilike(f"%{search}%") | Dataset.original_filename.ilike(f"%{search}%"))
    page, meta = paginate(q.order_by(Dataset.created_at.desc()))
    return jsonify(ok=True, items=[d.to_dict() for d in page.items], meta=meta)


@admin_api_bp.post("/datasets/inspect")
def inspect_dataset():
    return jsonify(ok=True, **datasets.inspect_upload(request.files.get("file")))


@admin_api_bp.post("/datasets")
def import_dataset():
    data = payload()
    mapping = data.get("mapping") or {}
    if not isinstance(mapping, dict):
        raise v.ValidationError("Column mapping is invalid.")
    dataset = datasets.import_dataset(data.get("token"), data.get("name"), data.get("filename"), mapping,
                                      current_user.id)
    return jsonify(ok=True, item=dataset.to_dict(), message=f"Imported {dataset.row_count} monthly records."), 201


@admin_api_bp.delete("/datasets/<int:dataset_id>")
def delete_dataset(dataset_id):
    datasets.delete_dataset(db.get_or_404(Dataset, dataset_id))
    return jsonify(ok=True, message="Dataset deleted.")


@admin_api_bp.get("/datasets/<int:dataset_id>/records")
def dataset_records(dataset_id):
    db.get_or_404(Dataset, dataset_id)
    q = DatasetRecord.query.filter_by(dataset_id=dataset_id)
    region = request.args.get("region")
    if region:
        q = q.filter(DatasetRecord.region == region)
    search = (request.args.get("q") or "").strip()
    if search:
        q = q.filter(DatasetRecord.region.ilike(f"%{search}%"))
    if request.args.get("imputed") == "1":
        q = q.filter(DatasetRecord.imputed.is_(True))
    page, meta = paginate(q.order_by(DatasetRecord.region, DatasetRecord.period), default_per_page=15)
    items = [{"region": r.region, "period": r.period.strftime("%Y-%m"), "units": round(r.units, 2),
              "imputed": r.imputed} for r in page.items]
    return jsonify(ok=True, items=items, meta=meta)


@admin_api_bp.get("/datasets/<int:dataset_id>/export.csv")
def export_dataset(dataset_id):
    dataset = db.get_or_404(Dataset, dataset_id)
    rows = [[r.period.year, r.period.month, r.region, r.units, int(r.imputed)]
            for r in dataset.records.order_by(DatasetRecord.region, DatasetRecord.period)]
    csv = reports.to_csv(["Year", "Month", "State", "Units", "Imputed"], rows)
    return Response(csv, mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="dataset-{dataset.id}-clean.csv"'})


# ================================================================ models API
@admin_api_bp.get("/models")
def list_runs():
    page, meta = paginate(ModelRun.query.order_by(ModelRun.created_at.desc()))
    return jsonify(ok=True, items=[r.to_dict() for r in page.items], meta=meta)


@admin_api_bp.post("/models")
def start_run():
    data = payload()
    params = forecasting.validate_params(data.get("params") or {})
    ids = [int(i) for i in (data.get("dataset_ids") or []) if str(i).isdigit()]
    found = [d.id for d in Dataset.query.filter(Dataset.id.in_(ids))] if ids else []
    include_households = bool(data.get("include_households", True))
    if not found and not include_households:
        raise v.ValidationError("Select at least one dataset or include household readings.")
    if ModelRun.query.filter(ModelRun.status.in_([RUN_QUEUED, RUN_RUNNING])).count():
        return json_error("A training run is already in progress.", 409)

    run = ModelRun(created_by=current_user.id, params=params, dataset_ids=found,
                   include_households=include_households)
    db.session.add(run)
    db.session.commit()
    training_jobs.start(run)
    return jsonify(ok=True, item=run.to_dict(), message="Training started."), 202


@admin_api_bp.get("/models/<int:run_id>")
def run_status(run_id):
    run = db.get_or_404(ModelRun, run_id)
    return jsonify(ok=True, item=run.to_dict(full=request.args.get("full") == "1"))


@admin_api_bp.post("/models/<int:run_id>/activate")
def activate_run(run_id):
    run = db.get_or_404(ModelRun, run_id)
    if run.status != "completed":
        return json_error("Only completed runs can be activated.", 409)
    training_jobs.activate(run)
    db.session.commit()
    return jsonify(ok=True, message=f"Run #{run.id} is now the production model.")


@admin_api_bp.delete("/models/<int:run_id>")
def delete_run(run_id):
    run = db.get_or_404(ModelRun, run_id)
    if run.status in (RUN_QUEUED, RUN_RUNNING):
        return json_error("A running training job cannot be deleted.", 409)
    if run.is_active:
        return json_error("Activate another run before deleting the production model.", 409)
    if run.artifact_dir:
        forecasting.forget_models(run.artifact_dir)
        shutil.rmtree(Path(run.artifact_dir), ignore_errors=True)
    db.session.delete(run)
    db.session.commit()
    return jsonify(ok=True, message="Run deleted.")


# ================================================================ tariffs API
@admin_api_bp.get("/tariffs")
def list_tariffs():
    return jsonify(ok=True, items=[p.to_dict() for p in TariffPlan.query.order_by(TariffPlan.name)])


@admin_api_bp.post("/tariffs")
def create_tariff():
    plan = billing.save_plan(payload())
    db.session.commit()
    return jsonify(ok=True, item=plan.to_dict(), message="Tariff plan created."), 201


@admin_api_bp.put("/tariffs/<int:plan_id>")
def update_tariff(plan_id):
    plan = billing.save_plan(payload(), db.get_or_404(TariffPlan, plan_id))
    db.session.commit()
    return jsonify(ok=True, item=plan.to_dict(), message="Tariff plan saved.")


@admin_api_bp.post("/tariffs/<int:plan_id>/default")
def default_tariff(plan_id):
    billing.set_default(db.get_or_404(TariffPlan, plan_id))
    db.session.commit()
    return jsonify(ok=True, message="Default tariff updated.")


@admin_api_bp.delete("/tariffs/<int:plan_id>")
def delete_tariff(plan_id):
    plan = db.get_or_404(TariffPlan, plan_id)
    if plan.is_default:
        return json_error("Set another plan as default before deleting this one.", 409)
    Household.query.filter_by(tariff_plan_id=plan.id).update({"tariff_plan_id": None})
    db.session.delete(plan)
    db.session.commit()
    return jsonify(ok=True, message="Tariff plan deleted.")


# ================================================================ users API
@admin_api_bp.get("/users")
def list_users():
    q = User.query
    search = (request.args.get("q") or "").strip()
    if search:
        q = q.filter(User.name.ilike(f"%{search}%") | User.email.ilike(f"%{search}%"))
    if request.args.get("role") in {ROLE_USER, ROLE_ADMIN}:
        q = q.filter_by(role=request.args["role"])
    page, meta = paginate(q.order_by(User.created_at.desc()))
    return jsonify(ok=True, items=[u.to_dict() for u in page.items], meta=meta)


@admin_api_bp.patch("/users/<int:user_id>")
def update_user(user_id):
    user = db.get_or_404(User, user_id)
    if user.id == current_user.id:
        return json_error("You cannot change your own role or status.", 409)
    data = payload()
    if "role" in data:
        user.role = v.choice(data, "role", "Role", {ROLE_USER, ROLE_ADMIN})
    if "active" in data:
        user.active = bool(data["active"])
    db.session.commit()
    return jsonify(ok=True, item=user.to_dict(), message="User updated.")


@admin_api_bp.delete("/users/<int:user_id>")
def delete_user(user_id):
    user = db.get_or_404(User, user_id)
    if user.id == current_user.id:
        abort(409, description="You cannot delete your own account.")
    db.session.delete(user)
    db.session.commit()
    return jsonify(ok=True, message="User deleted.")
