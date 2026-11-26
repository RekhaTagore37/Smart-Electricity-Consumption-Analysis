from app.extensions import db
from app.models.base import TimestampMixin


class Dataset(TimestampMixin, db.Model):
    """An uploaded historical consumption dataset (long format: period, region, units)."""

    __tablename__ = "datasets"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, unique=True)
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), nullable=False)
    uploaded_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    column_mapping = db.Column(db.JSON, nullable=False, default=dict)
    summary = db.Column(db.JSON, nullable=False, default=dict)  # preprocessing report
    row_count = db.Column(db.Integer, nullable=False, default=0)
    region_count = db.Column(db.Integer, nullable=False, default=0)
    period_start = db.Column(db.Date)
    period_end = db.Column(db.Date)

    uploader = db.relationship("User")
    records = db.relationship(
        "DatasetRecord", back_populates="dataset", cascade="all, delete-orphan", lazy="dynamic",
        passive_deletes=True,
    )

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "original_filename": self.original_filename,
            "row_count": self.row_count,
            "region_count": self.region_count,
            "period_start": self.period_start.strftime("%b %Y") if self.period_start else None,
            "period_end": self.period_end.strftime("%b %Y") if self.period_end else None,
            "uploaded_by": self.uploader.name if self.uploader else None,
            "created_at": self.created_at.isoformat(),
            "summary": self.summary,
        }


class DatasetRecord(db.Model):
    __tablename__ = "dataset_records"

    id = db.Column(db.Integer, primary_key=True)
    dataset_id = db.Column(db.Integer, db.ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    region = db.Column(db.String(120), nullable=False)
    period = db.Column(db.Date, nullable=False)
    units = db.Column(db.Float, nullable=False)
    imputed = db.Column(db.Boolean, nullable=False, default=False)

    dataset = db.relationship("Dataset", back_populates="records")

    __table_args__ = (
        db.UniqueConstraint("dataset_id", "region", "period", name="uq_record_dataset_region_period"),
        db.Index("ix_record_dataset_region", "dataset_id", "region"),
        db.Index("ix_record_dataset_period", "dataset_id", "period"),
    )
