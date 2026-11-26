"""Telescopic slab bill estimation driven entirely by tariff data stored in the database."""
from __future__ import annotations

from app.extensions import db
from app.models import TariffBand, TariffPlan, TariffSlab


class TariffError(ValueError):
    pass


def default_plan() -> TariffPlan | None:
    return TariffPlan.query.filter_by(is_default=True).first() or TariffPlan.query.order_by(TariffPlan.id).first()


def plan_for_household(household) -> TariffPlan | None:
    return household.tariff_plan or default_plan()


def select_band(plan: TariffPlan, units: float) -> TariffBand:
    bands = sorted(plan.bands, key=lambda b: (b.max_total_units is None, b.max_total_units or 0))
    for band in bands:
        if band.max_total_units is None or units <= band.max_total_units:
            return band
    raise TariffError(f"Tariff '{plan.name}' has no band covering {units:.0f} units.")


def compute_bill(units: float, plan: TariffPlan) -> dict:
    if units < 0:
        raise TariffError("Units cannot be negative.")
    if plan is None or not plan.bands:
        raise TariffError("No tariff plan is configured. An administrator must add one.")

    band = select_band(plan, units)
    lines, energy = [], 0.0
    for slab in band.slabs:
        upper = slab.end_unit if slab.end_unit is not None else float("inf")
        billable = max(0.0, min(units, upper) - slab.start_unit)
        if billable <= 0:
            continue
        amount = billable * slab.rate
        energy += amount
        lines.append({
            "range": f"{slab.start_unit:g}–{slab.end_unit:g}" if slab.end_unit is not None else f"> {slab.start_unit:g}",
            "units": round(billable, 2),
            "rate": slab.rate,
            "amount": round(amount, 2),
        })

    duty = units * plan.duty_per_unit
    total = energy + band.customer_charge + duty
    return {
        "plan": plan.name,
        "band": band.name,
        "units": round(units, 2),
        "lines": lines,
        "energy_charge": round(energy, 2),
        "customer_charge": round(band.customer_charge, 2),
        "duty": round(duty, 2),
        "total": round(total, 2),
    }


def save_plan(data: dict, plan: TariffPlan | None = None) -> TariffPlan:
    """Create or fully replace a plan from validated JSON: {name, state, description,
    duty_per_unit, bands: [{name, max_total_units, customer_charge, slabs: [{start_unit,
    end_unit, rate}]}]}."""
    name = (data.get("name") or "").strip()
    if not name:
        raise TariffError("Plan name is required.")
    clash = TariffPlan.query.filter(TariffPlan.name == name)
    if plan:
        clash = clash.filter(TariffPlan.id != plan.id)
    if clash.first():
        raise TariffError("A tariff plan with this name already exists.")

    bands = data.get("bands") or []
    if not bands:
        raise TariffError("Add at least one band.")

    plan = plan or TariffPlan()
    plan.name = name
    plan.state = (data.get("state") or "").strip() or "—"
    plan.description = (data.get("description") or "").strip()
    plan.duty_per_unit = _num(data.get("duty_per_unit", 0), "Duty per unit")
    plan.bands.clear()
    db.session.flush()

    for pos, b in enumerate(bands):
        slabs = b.get("slabs") or []
        if not slabs:
            raise TariffError(f"Band '{b.get('name') or pos + 1}' needs at least one slab.")
        max_total = b.get("max_total_units")
        band = TariffBand(
            name=(b.get("name") or f"Band {pos + 1}").strip(),
            max_total_units=None if max_total in (None, "") else _num(max_total, "Band limit"),
            customer_charge=_num(b.get("customer_charge", 0), "Customer charge"),
            position=pos,
        )
        prev_end = None
        for s in sorted(slabs, key=lambda s: float(s.get("start_unit") or 0)):
            start = _num(s.get("start_unit", 0), "Slab start")
            end = s.get("end_unit")
            end = None if end in (None, "") else _num(end, "Slab end")
            if end is not None and end <= start:
                raise TariffError("Each slab's end must be greater than its start.")
            if prev_end is not None and start != prev_end:
                raise TariffError(f"Slabs in '{band.name}' must be contiguous (gap or overlap at {start:g}).")
            band.slabs.append(TariffSlab(start_unit=start, end_unit=end, rate=_num(s.get("rate"), "Rate")))
            prev_end = end
        plan.bands.append(band)

    if data.get("is_default") or not TariffPlan.query.filter_by(is_default=True).count():
        set_default(plan)
    db.session.add(plan)
    return plan


def set_default(plan: TariffPlan) -> None:
    TariffPlan.query.filter(TariffPlan.is_default.is_(True)).update({"is_default": False})
    plan.is_default = True


def _num(value, label: str) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise TariffError(f"{label} must be a number.") from None
    if v < 0:
        raise TariffError(f"{label} cannot be negative.")
    return v


# Seed data: TSSPDCL/TSNPDCL LT-I Domestic energy rates (INR/unit) as published in the
# TSERC retail supply tariff order FY2022-23. Customer charges are left at 0 and electricity
# duty at 0 so that no unverified figure is presented as fact; admins should verify all
# values against the current tariff order and edit them from the Tariffs screen.
TELANGANA_DOMESTIC = {
    "name": "Telangana LT-I Domestic",
    "state": "Telangana",
    "description": "Energy charges per TSERC tariff order FY2022-23 (LT-I Domestic). "
                   "Verify against the current tariff order; customer charges and duty must be entered by an admin.",
    "duty_per_unit": 0,
    "is_default": True,
    "bands": [
        {"name": "LT-I(A) up to 100 units", "max_total_units": 100, "customer_charge": 0,
         "slabs": [{"start_unit": 0, "end_unit": 50, "rate": 1.95},
                   {"start_unit": 50, "end_unit": 100, "rate": 3.10}]},
        {"name": "LT-I(B)(i) 101–200 units", "max_total_units": 200, "customer_charge": 0,
         "slabs": [{"start_unit": 0, "end_unit": 100, "rate": 3.40},
                   {"start_unit": 100, "end_unit": 200, "rate": 4.80}]},
        {"name": "LT-I(B)(ii) above 200 units", "max_total_units": None, "customer_charge": 0,
         "slabs": [{"start_unit": 0, "end_unit": 200, "rate": 5.10},
                   {"start_unit": 200, "end_unit": 300, "rate": 7.70},
                   {"start_unit": 300, "end_unit": 400, "rate": 9.00},
                   {"start_unit": 400, "end_unit": 800, "rate": 9.50},
                   {"start_unit": 800, "end_unit": None, "rate": 10.00}]},
    ],
}
