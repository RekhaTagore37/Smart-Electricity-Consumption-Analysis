"""Loads monthly consumption series from the database for training and forecasting."""
from __future__ import annotations

import pandas as pd

from app.extensions import db
from app.models import DatasetRecord, Household, MeterReading


def _continuous(df: pd.DataFrame) -> pd.Series:
    s = df.set_index("period")["units"].sort_index()
    s.index = pd.to_datetime(s.index)
    full = pd.date_range(s.index.min(), s.index.max(), freq="MS")
    return s.reindex(full).interpolate(method="linear", limit_direction="both")


def dataset_series(dataset_ids: list[int]) -> dict[str, pd.Series]:
    if not dataset_ids:
        return {}
    rows = db.session.execute(
        db.select(DatasetRecord.dataset_id, DatasetRecord.region, DatasetRecord.period, DatasetRecord.units)
        .where(DatasetRecord.dataset_id.in_(dataset_ids))
    ).all()
    if not rows:
        return {}
    df = pd.DataFrame(rows, columns=["dataset_id", "region", "period", "units"])
    return {f"ds{ds}:{region}": _continuous(g) for (ds, region), g in df.groupby(["dataset_id", "region"])}


def household_series(household: Household) -> pd.Series:
    rows = db.session.execute(
        db.select(MeterReading.period, MeterReading.units).where(MeterReading.household_id == household.id)
    ).all()
    if not rows:
        return pd.Series(dtype=float)
    return _continuous(pd.DataFrame(rows, columns=["period", "units"]))


def all_household_series() -> dict[str, pd.Series]:
    out = {}
    for hh in Household.query.all():
        s = household_series(hh)
        if len(s):
            out[f"hh{hh.id}"] = s
    return out
