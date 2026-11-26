"""Runs model training in a background thread and streams progress into the ModelRun row."""
from __future__ import annotations

import logging
import threading
import traceback
from pathlib import Path

from flask import current_app

from app.extensions import db
from app.models import RUN_DONE, RUN_FAILED, RUN_QUEUED, RUN_RUNNING, ModelRun
from app.models.base import utcnow
from app.services import forecasting
from app.services.series import all_household_series, dataset_series

log = logging.getLogger(__name__)
_lock = threading.Lock()


class TrainingBusy(RuntimeError):
    pass


def active_run() -> ModelRun | None:
    return ModelRun.query.filter_by(is_active=True, status=RUN_DONE).first()


def activate(run: ModelRun) -> None:
    ModelRun.query.filter(ModelRun.is_active.is_(True)).update({"is_active": False})
    run.is_active = True


def start(run: ModelRun) -> None:
    if ModelRun.query.filter(ModelRun.status.in_([RUN_QUEUED, RUN_RUNNING]), ModelRun.id != run.id).count():
        raise TrainingBusy("Another training run is already in progress.")
    app = current_app._get_current_object()
    threading.Thread(target=_execute, args=(app, run.id), daemon=True, name=f"train-{run.id}").start()


def _execute(app, run_id: int) -> None:
    with _lock, app.app_context():
        run = db.session.get(ModelRun, run_id)
        run.status, run.started_at, run.stage = RUN_RUNNING, utcnow(), "Loading data"
        run.append_log("Training started")
        db.session.commit()

        def report(stage, pct, message=None):
            if stage:
                run.stage = stage
            run.progress = max(run.progress, min(99, int(pct)))
            if message:
                run.append_log(message)
            db.session.commit()

        try:
            series = dataset_series(run.dataset_ids or [])
            if run.include_households:
                series.update(all_household_series())
            if not series:
                raise forecasting.ForecastError("No data selected. Upload a dataset or include household readings.")
            report(None, 2, f"Loaded {len(series)} monthly series")

            artifact_dir = Path(app.config["MODEL_DIR"]) / f"run_{run.id}"
            result = forecasting.train(series, run.params, artifact_dir, report)

            run.metrics = result["metrics"]
            run.training_history = result["history"]
            run.test_samples = result["test_samples"]
            run.entropy_report = result["entropy_report"]
            run.data_summary = result["data_summary"]
            run.artifact_dir = str(artifact_dir)
            run.status, run.progress, run.stage = RUN_DONE, 100, "Completed"
            run.finished_at = utcnow()
            run.append_log("Training completed")
            if not active_run():
                activate(run)
                run.append_log("Activated as the production model (no model was active)")
            db.session.commit()
        except Exception as exc:  # any failure must be visible in the UI, not silently lost
            db.session.rollback()
            run = db.session.get(ModelRun, run_id)
            run.status, run.stage, run.finished_at = RUN_FAILED, "Failed", utcnow()
            run.error = str(exc) if isinstance(exc, forecasting.ForecastError) else f"{type(exc).__name__}: {exc}"
            run.append_log(traceback.format_exc() if not isinstance(exc, forecasting.ForecastError) else str(exc))
            db.session.commit()
            log.exception("Training run %s failed", run_id)


def mark_interrupted_runs() -> None:
    """Runs left queued/running by a previous process can never finish."""
    stale = ModelRun.query.filter(ModelRun.status.in_([RUN_QUEUED, RUN_RUNNING])).all()
    for run in stale:
        run.status, run.stage, run.error = RUN_FAILED, "Interrupted", "The server restarted during training."
    if stale:
        db.session.commit()
