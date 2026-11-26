from app.extensions import db
from app.models.base import TimestampMixin, utcnow

APPLIANCE_CATEGORIES = [
    "cooling",       # AC, air cooler
    "refrigeration", # refrigerator, freezer
    "fan",
    "lighting",
    "heating",       # geyser, iron, room heater
    "kitchen",       # microwave, induction, mixer
    "laundry",
    "entertainment", # TV, set-top box
    "computing",
    "pump",
    "other",
]


class Household(TimestampMixin, db.Model):
    __tablename__ = "households"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    state = db.Column(db.String(80), nullable=False, default="Telangana")
    connection_number = db.Column(db.String(60))
    threshold_units = db.Column(db.Float, nullable=False, default=200.0)
    tariff_plan_id = db.Column(db.Integer, db.ForeignKey("tariff_plans.id", ondelete="SET NULL"))

    owner = db.relationship("User", back_populates="households")
    tariff_plan = db.relationship("TariffPlan")
    readings = db.relationship(
        "MeterReading", back_populates="household", cascade="all, delete-orphan",
        order_by="MeterReading.period", lazy="dynamic", passive_deletes=True,
    )
    appliances = db.relationship(
        "Appliance", back_populates="household", cascade="all, delete-orphan", lazy="dynamic"
    )
    predictions = db.relationship(
        "Prediction", back_populates="household", cascade="all, delete-orphan", lazy="dynamic"
    )
    alerts = db.relationship("Alert", back_populates="household", cascade="all, delete-orphan", lazy="dynamic")

    __table_args__ = (
        db.UniqueConstraint("user_id", "name", name="uq_household_user_name"),
        db.CheckConstraint("threshold_units > 0", name="ck_household_threshold"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "state": self.state,
            "connection_number": self.connection_number,
            "threshold_units": self.threshold_units,
            "tariff_plan_id": self.tariff_plan_id,
            "tariff_plan": self.tariff_plan.name if self.tariff_plan else None,
            "reading_count": self.readings.count(),
        }


class MeterReading(TimestampMixin, db.Model):
    """Monthly household consumption in units (kWh). `period` is always the 1st of the month."""

    __tablename__ = "meter_readings"

    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(
        db.Integer, db.ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    period = db.Column(db.Date, nullable=False, index=True)
    units = db.Column(db.Float, nullable=False)
    source = db.Column(db.String(20), nullable=False, default="manual")
    note = db.Column(db.String(255))

    household = db.relationship("Household", back_populates="readings")

    __table_args__ = (
        db.UniqueConstraint("household_id", "period", name="uq_reading_household_period"),
        db.CheckConstraint("units >= 0", name="ck_reading_units"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "period": self.period.strftime("%Y-%m"),
            "label": self.period.strftime("%b %Y"),
            "units": round(self.units, 2),
            "source": self.source,
            "note": self.note or "",
        }


class Appliance(TimestampMixin, db.Model):
    __tablename__ = "appliances"

    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(
        db.Integer, db.ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = db.Column(db.String(80), nullable=False)
    category = db.Column(db.String(30), nullable=False, default="other")
    watts = db.Column(db.Float, nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    hours_per_day = db.Column(db.Float, nullable=False)
    days_per_month = db.Column(db.Integer, nullable=False, default=30)

    household = db.relationship("Household", back_populates="appliances")

    __table_args__ = (
        db.CheckConstraint("watts > 0", name="ck_appliance_watts"),
        db.CheckConstraint("quantity >= 1", name="ck_appliance_qty"),
        db.CheckConstraint("hours_per_day >= 0 AND hours_per_day <= 24", name="ck_appliance_hours"),
        db.CheckConstraint("days_per_month >= 0 AND days_per_month <= 31", name="ck_appliance_days"),
    )

    @property
    def monthly_kwh(self) -> float:
        return self.watts * self.quantity * self.hours_per_day * self.days_per_month / 1000.0

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "watts": self.watts,
            "quantity": self.quantity,
            "hours_per_day": self.hours_per_day,
            "days_per_month": self.days_per_month,
            "monthly_kwh": round(self.monthly_kwh, 2),
        }


class Alert(db.Model):
    __tablename__ = "alerts"

    id = db.Column(db.Integer, primary_key=True)
    household_id = db.Column(
        db.Integer, db.ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    prediction_id = db.Column(db.Integer, db.ForeignKey("predictions.id", ondelete="SET NULL"))
    level = db.Column(db.String(20), nullable=False)  # approaching | exceeded
    kind = db.Column(db.String(20), nullable=False, default="forecast")  # forecast | usage | spike | appliance
    dedupe_key = db.Column(db.String(60), index=True)  # one live alert per condition (e.g. "usage:2025-04")
    title = db.Column(db.String(160), nullable=False)
    message = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    household = db.relationship("Household", back_populates="alerts")

    def to_dict(self):
        return {
            "id": self.id,
            "household": self.household.name,
            "level": self.level,
            "kind": self.kind or "forecast",
            "title": self.title,
            "message": self.message,
            "is_read": self.is_read,
            "created_at": self.created_at.isoformat(),
        }
