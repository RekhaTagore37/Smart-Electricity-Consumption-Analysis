import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

from flask import Flask, jsonify, render_template, request
from flask_login import current_user
from flask_wtf.csrf import CSRFError
from werkzeug.exceptions import HTTPException

from config import CONFIGS
from app.extensions import csrf, db, login_manager


def create_app(config_name: str | None = None) -> Flask:
    config_name = config_name or os.getenv("FLASK_ENV_NAME", "development")
    app = Flask(__name__, instance_relative_config=False)
    app.config.from_object(CONFIGS[config_name])

    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY is not set. Copy .env.example to .env and set a random SECRET_KEY.")

    for key in ("INSTANCE_DIR", "UPLOAD_DIR", "MODEL_DIR"):
        Path(app.config[key]).mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    _configure_logging(app)
    _register_blueprints(app)
    _register_error_handlers(app)
    _register_context(app)

    from app.cli import register_cli
    register_cli(app)

    with app.app_context():
        from app import models  # noqa: F401  (register tables)
        db.create_all()
        _upgrade_schema()
        _seed_reference_data()
        if not app.testing:
            from app.services.training_jobs import mark_interrupted_runs
            mark_interrupted_runs()
    return app


def _upgrade_schema():
    """Add columns introduced after a database was first created (create_all never alters tables)."""
    from sqlalchemy import inspect, text

    existing = {c["name"] for c in inspect(db.engine).get_columns("alerts")}
    added = {
        "kind": "ALTER TABLE alerts ADD COLUMN kind VARCHAR(20) NOT NULL DEFAULT 'forecast'",
        "dedupe_key": "ALTER TABLE alerts ADD COLUMN dedupe_key VARCHAR(60)",
    }
    with db.engine.begin() as conn:
        for column, ddl in added.items():
            if column not in existing:
                conn.execute(text(ddl))


def _seed_reference_data():
    """The default tariff is reference data required for bill estimation."""
    from app.models import TariffPlan
    from app.services import billing

    if TariffPlan.query.count() == 0:
        billing.save_plan(billing.TELANGANA_DOMESTIC)
        db.session.commit()


def _register_blueprints(app):
    from app.routes.admin import admin_api_bp, admin_bp
    from app.routes.api import api_bp
    from app.routes.auth import auth_bp
    from app.routes.main import main_bp
    from app.routes.pages import pages_bp

    for bp in (main_bp, auth_bp, pages_bp, api_bp, admin_bp, admin_api_bp):
        app.register_blueprint(bp)


def _wants_json() -> bool:
    return request.path.startswith("/api/") or request.accept_mimetypes.best == "application/json"


def _register_error_handlers(app):
    @app.errorhandler(CSRFError)
    def csrf_error(err):
        msg = "Your session expired. Refresh the page and try again."
        if _wants_json():
            return jsonify(ok=False, error=msg), 400
        return render_template("pages/error.html", code=400, title="Session expired", message=msg), 400

    @app.errorhandler(HTTPException)
    def http_error(err):
        messages = {
            401: "Please sign in to continue.",
            403: "You do not have permission to access this page.",
            404: "We couldn't find what you were looking for.",
            405: "This action is not allowed.",
            409: err.description,
            413: f"File is too large. The limit is {app.config['MAX_CONTENT_LENGTH'] // (1024 * 1024)} MB.",
        }
        msg = messages.get(err.code, err.description)
        if _wants_json():
            return jsonify(ok=False, error=msg), err.code
        if err.code == 401:
            return login_manager.unauthorized()
        return render_template("pages/error.html", code=err.code, title=err.name, message=msg), err.code

    @app.errorhandler(Exception)
    def server_error(err):
        app.logger.exception("Unhandled error on %s %s", request.method, request.path)
        db.session.rollback()
        msg = "Something went wrong on our side. The error has been logged."
        if _wants_json():
            return jsonify(ok=False, error=msg), 500
        return render_template("pages/error.html", code=500, title="Server error", message=msg), 500


def _register_context(app):
    import math

    app.jinja_env.filters["cos_"] = math.cos
    app.jinja_env.filters["sin_"] = math.sin

    @app.context_processor
    def inject_globals():
        ctx = {"unread_alerts": 0, "households": [], "active_household": None}
        if current_user.is_authenticated:
            from app.models import Alert, Household
            from app.utils.http import current_household
            ctx["households"] = current_user.households.order_by(Household.name).all()
            ctx["active_household"] = current_household(required=False)
            ctx["unread_alerts"] = (
                Alert.query.join(Household).filter(Household.user_id == current_user.id, Alert.is_read.is_(False)).count()
            )
        return ctx


def _configure_logging(app):
    app.logger.setLevel(app.config["LOG_LEVEL"])
    if app.testing:
        return
    log_dir = Path(app.config["INSTANCE_DIR"]) / "logs"
    log_dir.mkdir(exist_ok=True)
    handler = RotatingFileHandler(log_dir / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.setLevel(app.config["LOG_LEVEL"])
    app.logger.addHandler(handler)
    logging.getLogger("app").addHandler(handler)
