from app.extensions import db
from app.models.base import TimestampMixin, utcnow

RUN_QUEUED, RUN_RUNNING, RUN_DONE, RUN_FAILED = "queued", "running", "completed", "failed"

VARIANT_PROPOSED = "ceemdan_se_lstm"
VARIANT_LSTM = "lstm"
VARIANT_LABELS = {
    VARIANT_PROPOSED: "MCEEMDAN-SE-LSTM",
    VARIANT_LSTM: "LSTM",
    "persistence": "Naive (last month)",
    "seasonal_naive": "Seasonal naive (same month last year)",
}


class ModelRun(TimestampMixin, db.Model):
    __tablename__ = "model_runs"

    id = db.Column(db.Integer, primary_key=True)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    status = db.Column(db.String(20), nullable=False, default=RUN_QUEUED, index=True)
    params = db.Column(db.JSON, nullable=False, default=dict)
    dataset_ids = db.Column(db.JSON, nullable=False, default=list)
    include_households = db.Column(db.Boolean, nullable=False, default=True)
    metrics = db.Column(db.JSON, nullable=False, default=dict)
    training_history = db.Column(db.JSON, nullable=False, default=dict)
    test_samples = db.Column(db.JSON, nullable=False, default=dict)
    entropy_report = db.Column(db.JSON, nullable=False, default=list)
    data_summary = db.Column(db.JSON, nullable=False, default=dict)
    artifact_dir = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, nullable=False, default=False, index=True)
    progress = db.Column(db.Integer, nullable=False, default=0)
    stage = db.Column(db.String(120), default="Queued")
    log = db.Column(db.Text, nullable=False, default="")
    error = db.Column(db.Text)
    started_at = db.Column(db.DateTime)
    finished_at = db.Column(db.DateTime)

    creator = db.relationship("User")

    def append_log(self, line: str) -> None:
        stamp = utcnow().strftime("%H:%M:%S")
        self.log = (self.log or "") + f"[{stamp}] {line}\n"

    def to_dict(self, full: bool = False):
        data = {
            "id": self.id,
            "status": self.status,
            "stage": self.stage,
            "progress": self.progress,
            "is_active": self.is_active,
            "params": self.params,
            "dataset_ids": self.dataset_ids,
            "include_households": self.include_households,
            "metrics": self.metrics,
            "created_by": self.creator.name if self.creator else None,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "error": self.error,
        }
        if full:
            data.update(
                training_history=self.training_history,
                test_samples=self.test_samples,
                entropy_report=self.entropy_report,
                data_summary=self.data_summary,
                log=self.log,
            )
        return data


class Prediction(db.Model):
    __tablename__ = "predictions"

    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(
        db.Integer, db.ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_run_id = db.Column(db.Integer, db.ForeignKey("model_runs.id", ondelete="SET NULL"))
    variant = db.Column(db.String(40), nullable=False)
    target_period = db.Column(db.Date, nullable=False, index=True)
    predicted_units = db.Column(db.Float, nullable=False)
    estimated_bill = db.Column(db.Float)
    bill_breakdown = db.Column(db.JSON, nullable=False, default=dict)
    threshold_units = db.Column(db.Float, nullable=False)
    alert_level = db.Column(db.String(20), nullable=False)
    insights = db.Column(db.JSON, nullable=False, default=list)
    decomposition = db.Column(db.JSON, nullable=False, default=dict)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    household = db.relationship("Household", back_populates="predictions")
    model_run = db.relationship("ModelRun")

    def to_dict(self, actual_units=None):
        error = None
        if actual_units is not None:
            error = round(self.predicted_units - actual_units, 2)
        return {
            "id": self.id,
            "household": self.household.name,
            "variant": self.variant,
            "variant_label": VARIANT_LABELS.get(self.variant, self.variant),
            "model_run_id": self.model_run_id,
            "target_period": self.target_period.strftime("%Y-%m"),
            "target_label": self.target_period.strftime("%b %Y"),
            "predicted_units": round(self.predicted_units, 2),
            "actual_units": round(actual_units, 2) if actual_units is not None else None,
            "error": error,
            "estimated_bill": round(self.estimated_bill, 2) if self.estimated_bill is not None else None,
            "bill_breakdown": self.bill_breakdown,
            "threshold_units": self.threshold_units,
            "remaining_units": round(self.threshold_units - self.predicted_units, 2),
            "alert_level": self.alert_level,
            "insights": self.insights,
            "decomposition": self.decomposition,
            "created_at": self.created_at.isoformat(),
        }
