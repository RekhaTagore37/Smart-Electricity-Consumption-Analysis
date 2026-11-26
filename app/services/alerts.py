"""Alert engine. Each condition has a dedupe key, so re-saving data updates the existing alert
instead of stacking duplicates, and an alert disappears when its condition no longer holds.

Kinds:
  forecast   predicted units approach / exceed the household limit   (key forecast:YYYY-MM)
  usage      a recorded month approached / exceeded the limit          (key usage:YYYY-MM)
  spike      a recorded month is well above the previous 3-month avg   (key spike:YYYY-MM)
  appliance  the appliance inventory alone approaches / exceeds limit  (key appliance)
"""
from __future__ import annotations

from flask import current_app

from app.extensions import db
from app.models import Alert, MeterReading
from app.models.base import utcnow

SPIKE_RATIO = 1.25  # 25 % above the trailing 3-month average


def upsert(household, key: str, kind: str, level: str, title: str, message: str, prediction_id=None) -> Alert:
    alert = Alert.query.filter_by(household_id=household.id, dedupe_key=key).first()
    if alert is None:
        alert = Alert(household=household, dedupe_key=key, kind=kind)
        db.session.add(alert)
    changed = (alert.level, alert.message) != (level, message)
    alert.level, alert.title, alert.message, alert.kind = level, title, message, kind
    if prediction_id is not None:
        alert.prediction_id = prediction_id
    if changed:  # resurface an alert whose content changed
        alert.is_read = False
        alert.created_at = utcnow()
    return alert


def clear(household, key: str) -> None:
    Alert.query.filter_by(household_id=household.id, dedupe_key=key).delete()


def level_for(units: float, threshold: float) -> str | None:
    if units >= threshold:
        return "exceeded"
    if units >= threshold * current_app.config["WARNING_RATIO"]:
        return "approaching"
    return None


def evaluate_latest_reading(household) -> None:
    """Usage and spike checks for the household's most recent month."""
    # Query directly: the relationship's built-in ascending order would take precedence over .desc().
    recent = (MeterReading.query.filter_by(household_id=household.id)
              .order_by(MeterReading.period.desc()).limit(4).all())
    if not recent:
        return
    latest, previous = recent[0], recent[1:]
    month = latest.period.strftime("%Y-%m")
    label = latest.period.strftime("%b %Y")
    threshold = household.threshold_units

    level = level_for(latest.units, threshold)
    if level:
        diff = latest.units - threshold
        upsert(household, f"usage:{month}", "usage", level,
               f"{label} usage {'exceeded' if level == 'exceeded' else 'is close to'} your {threshold:g}-unit limit",
               f"You recorded {latest.units:.1f} units in {label} — "
               + (f"{diff:.1f} units over the limit." if diff >= 0 else f"only {-diff:.1f} units below the limit."))
    else:
        clear(household, f"usage:{month}")

    if len(previous) == 3:
        avg = sum(r.units for r in previous) / 3
        if avg > 0 and latest.units >= avg * SPIKE_RATIO:
            upsert(household, f"spike:{month}", "spike", "approaching",
                   f"Unusual jump in consumption in {label}",
                   f"{label} used {latest.units:.1f} units, {(latest.units / avg - 1) * 100:.0f}% above your "
                   f"previous 3-month average of {avg:.1f} units. Check for new appliances or longer running hours.")
        else:
            clear(household, f"spike:{month}")


def clear_month(household, period) -> None:
    month = period.strftime("%Y-%m")
    clear(household, f"usage:{month}")
    clear(household, f"spike:{month}")


def evaluate_appliances(household) -> None:
    appliances = household.appliances.all()
    total = sum(a.monthly_kwh for a in appliances)
    level = level_for(total, household.threshold_units) if appliances else None
    if not level:
        clear(household, "appliance")
        return
    top = max(appliances, key=lambda a: a.monthly_kwh)
    upsert(household, "appliance", "appliance", level,
           f"Appliances alone {'exceed' if level == 'exceeded' else 'approach'} your {household.threshold_units:g}-unit limit",
           f"Your appliance list is estimated at {total:.1f} kWh/month. The largest is {top.name} "
           f"({top.monthly_kwh:.1f} kWh, {top.monthly_kwh / total * 100:.0f}%). Reducing its daily hours has the biggest effect.")


def refresh_household(household) -> None:
    """Re-run every data-driven check (e.g. after the limit changes)."""
    evaluate_latest_reading(household)
    evaluate_appliances(household)
