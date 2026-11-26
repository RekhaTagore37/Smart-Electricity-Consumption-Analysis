from app.extensions import db
from app.models.base import TimestampMixin


class TariffPlan(TimestampMixin, db.Model):
    """A telescopic slab tariff. The band is chosen by the month's total units, then the
    band's slabs are applied cumulatively (the structure used by Telangana LT-I domestic)."""

    __tablename__ = "tariff_plans"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, unique=True)
    state = db.Column(db.String(80), nullable=False)
    description = db.Column(db.Text)
    duty_per_unit = db.Column(db.Float, nullable=False, default=0.0)
    is_default = db.Column(db.Boolean, nullable=False, default=False)

    bands = db.relationship(
        "TariffBand", back_populates="plan", cascade="all, delete-orphan", order_by="TariffBand.position"
    )

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "state": self.state,
            "description": self.description or "",
            "duty_per_unit": self.duty_per_unit,
            "is_default": self.is_default,
            "bands": [b.to_dict() for b in self.bands],
        }


class TariffBand(db.Model):
    __tablename__ = "tariff_bands"

    id = db.Column(db.Integer, primary_key=True)
    plan_id = db.Column(db.Integer, db.ForeignKey("tariff_plans.id", ondelete="CASCADE"), nullable=False)
    name = db.Column(db.String(80), nullable=False)
    max_total_units = db.Column(db.Float)  # NULL = no upper limit
    customer_charge = db.Column(db.Float, nullable=False, default=0.0)
    position = db.Column(db.Integer, nullable=False, default=0)

    plan = db.relationship("TariffPlan", back_populates="bands")
    slabs = db.relationship(
        "TariffSlab", back_populates="band", cascade="all, delete-orphan", order_by="TariffSlab.start_unit"
    )

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "max_total_units": self.max_total_units,
            "customer_charge": self.customer_charge,
            "slabs": [s.to_dict() for s in self.slabs],
        }


class TariffSlab(db.Model):
    __tablename__ = "tariff_slabs"

    id = db.Column(db.Integer, primary_key=True)
    band_id = db.Column(db.Integer, db.ForeignKey("tariff_bands.id", ondelete="CASCADE"), nullable=False)
    start_unit = db.Column(db.Float, nullable=False)  # exclusive lower bound
    end_unit = db.Column(db.Float)  # inclusive upper bound, NULL = open-ended
    rate = db.Column(db.Float, nullable=False)  # INR per unit

    band = db.relationship("TariffBand", back_populates="slabs")

    __table_args__ = (db.CheckConstraint("rate >= 0", name="ck_slab_rate"),)

    def to_dict(self):
        return {"start_unit": self.start_unit, "end_unit": self.end_unit, "rate": self.rate}
