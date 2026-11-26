"""Exploratory data analysis over stored datasets: monthly, seasonal, yearly and region-wise."""
from __future__ import annotations

import pandas as pd

from app.extensions import db
from app.models import DatasetRecord

MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
# Indian climatic seasons (engineering assumption, documented in README)
SEASONS = {
    "Summer (Mar–Jun)": [3, 4, 5, 6],
    "Monsoon (Jul–Oct)": [7, 8, 9, 10],
    "Winter (Nov–Feb)": [11, 12, 1, 2],
}


def load_frame(dataset_id: int, regions: list[str] | None = None, year_from=None, year_to=None) -> pd.DataFrame:
    q = db.select(DatasetRecord.region, DatasetRecord.period, DatasetRecord.units, DatasetRecord.imputed).where(
        DatasetRecord.dataset_id == dataset_id
    )
    if regions:
        q = q.where(DatasetRecord.region.in_(regions))
    df = pd.DataFrame(db.session.execute(q).all(), columns=["region", "period", "units", "imputed"])
    if df.empty:
        return df
    df["period"] = pd.to_datetime(df["period"])
    if year_from:
        df = df[df["period"].dt.year >= int(year_from)]
    if year_to:
        df = df[df["period"].dt.year <= int(year_to)]
    return df


def regions_of(dataset_id: int) -> list[str]:
    rows = db.session.execute(
        db.select(DatasetRecord.region).where(DatasetRecord.dataset_id == dataset_id).distinct().order_by(DatasetRecord.region)
    ).scalars().all()
    return list(rows)


def summarize(df: pd.DataFrame) -> dict:
    if df.empty:
        return {"empty": True}

    monthly = df.groupby("period")["units"].sum().sort_index()
    peak_period = monthly.idxmax()
    month_profile = df.assign(m=df["period"].dt.month).groupby("m")["units"].mean()
    yearly = df.assign(y=df["period"].dt.year).groupby("y")["units"].sum().sort_index()
    yoy = yearly.pct_change() * 100

    season_totals = {}
    for name, months in SEASONS.items():
        season_totals[name] = round(float(df[df["period"].dt.month.isin(months)]["units"].mean() or 0), 2)

    by_region = df.groupby("region")["units"].agg(["sum", "mean"]).sort_values("sum", ascending=False)
    # Linear trend (units per month) over the aggregate series
    trend = None
    if len(monthly) >= 3:
        x = pd.Series(range(len(monthly)), dtype=float)
        slope = float(((x - x.mean()) * (monthly.values - monthly.mean())).sum() / ((x - x.mean()) ** 2).sum())
        trend = round(slope, 3)

    return {
        "empty": False,
        "kpis": {
            "total_units": round(float(df["units"].sum()), 2),
            "avg_monthly": round(float(monthly.mean()), 2),
            "regions": int(df["region"].nunique()),
            "months": int(monthly.size),
            "peak_period": peak_period.strftime("%b %Y"),
            "peak_units": round(float(monthly.max()), 2),
            "imputed_share": round(float(df["imputed"].mean() * 100), 2),
            "trend_per_month": trend,
        },
        "monthly": {"labels": [p.strftime("%Y-%m") for p in monthly.index], "values": [round(float(v), 2) for v in monthly.values]},
        "month_profile": {
            "labels": [MONTH_LABELS[m - 1] for m in month_profile.index],
            "values": [round(float(v), 2) for v in month_profile.values],
        },
        "seasonal": {"labels": list(season_totals), "values": list(season_totals.values())},
        "yearly": {
            "labels": [str(y) for y in yearly.index],
            "values": [round(float(v), 2) for v in yearly.values],
            "yoy": [None if pd.isna(v) else round(float(v), 2) for v in yoy.values],
        },
        "regions": [
            {"region": r, "total": round(float(row["sum"]), 2), "average": round(float(row["mean"]), 2)}
            for r, row in by_region.head(25).iterrows()
        ],
    }
