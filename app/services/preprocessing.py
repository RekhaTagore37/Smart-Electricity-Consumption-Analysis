"""Dataset ingestion: column detection, validation, cleaning and monthly aggregation.

Expected (from the PPT architecture): Year, Month, State, Energy units. A single date
column may be used instead of Year/Month; region is optional. Daily or sub-monthly data is
summed to monthly totals so every downstream module (bill, 200-unit threshold, forecasting)
works on consistent monthly units.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

MONTH_NAMES = {
    m.lower(): i
    for i, names in enumerate(
        [
            ("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"),
            ("may",), ("jun", "june"), ("jul", "july"), ("aug", "august"),
            ("sep", "sept", "september"), ("oct", "october"), ("nov", "november"), ("dec", "december"),
        ],
        start=1,
    )
    for m in names
}

CANDIDATES = {
    "date": ["date", "period", "month_year", "datetime", "timestamp", "billing_date", "reading_date"],
    "year": ["year", "yr"],
    "month": ["month", "mon", "month_name"],
    "region": ["state", "states", "region", "state_name", "location", "area", "city", "district",
               "household", "household_id", "house_id", "meter", "meter_id", "consumer", "consumer_id"],
    "units": ["units", "energy_units", "energy", "consumption", "energy_consumption", "usage", "kwh",
              "units_consumed", "energy_consumed", "consumption_kwh", "units_kwh", "load", "value"],
}


class DatasetError(ValueError):
    """Raised for user-correctable problems with an uploaded file."""


def normalise(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")


def read_table(path: Path) -> pd.DataFrame:
    try:
        if path.suffix.lower() == ".xlsx":
            df = pd.read_excel(path)
        else:
            df = pd.read_csv(path, encoding_errors="replace")
    except Exception as exc:  # pandas raises many parser-specific types
        raise DatasetError(f"Could not read the file: {exc}") from exc
    if df.empty or len(df.columns) < 2:
        raise DatasetError("The file has no data rows or fewer than two columns.")
    return df


def detect_mapping(columns: list[str]) -> dict:
    norm = {normalise(c): c for c in columns}
    mapping = {}
    for role, names in CANDIDATES.items():
        mapping[role] = next((norm[n] for n in names if n in norm), None)
    if mapping["units"] is None:  # fall back to a column containing a unit keyword
        mapping["units"] = next(
            (orig for n, orig in norm.items() if any(k in n for k in ("unit", "kwh", "consum", "energy"))), None
        )
    return mapping


def inspect(path: Path) -> dict:
    df = read_table(path)
    preview = df.head(8).astype(object).where(df.head(8).notna(), None)
    return {
        "columns": [str(c) for c in df.columns],
        "row_count": int(len(df)),
        "suggested_mapping": detect_mapping(list(df.columns)),
        "preview": preview.astype(str).replace("None", "").values.tolist(),
    }


def _parse_month(series: pd.Series) -> pd.Series:
    def one(v):
        if pd.isna(v):
            return np.nan
        s = str(v).strip().lower()
        if s in MONTH_NAMES:
            return MONTH_NAMES[s]
        try:
            m = int(float(s))
            return m if 1 <= m <= 12 else np.nan
        except ValueError:
            return MONTH_NAMES.get(s[:3], np.nan)

    return series.map(one)


def _build_dates(df: pd.DataFrame, mapping: dict) -> tuple[pd.Series, pd.Series]:
    """Returns (period = first of month, full timestamp used to detect sub-monthly data)."""
    date_col = mapping.get("date")
    if not date_col and mapping.get("month") and not mapping.get("year"):
        date_col = mapping["month"]  # a lone "Month" column holding values like 2024-05 or May 2024
    if date_col:
        ts = pd.to_datetime(df[date_col].astype(str), errors="coerce", dayfirst=False, format="mixed")
        return ts.dt.to_period("M").dt.to_timestamp(), ts
    if mapping.get("year") and mapping.get("month"):
        year = pd.to_numeric(df[mapping["year"]], errors="coerce")
        month = _parse_month(df[mapping["month"]])
        valid = year.between(1900, 2100) & month.notna()
        period = pd.to_datetime(
            pd.DataFrame({"year": year.where(valid), "month": month.where(valid), "day": 1}), errors="coerce"
        )
        return period, period
    raise DatasetError("Map either a Date column, or both Year and Month columns.")


def clean(df: pd.DataFrame, mapping: dict) -> tuple[pd.DataFrame, dict]:
    if not mapping.get("units") or mapping["units"] not in df.columns:
        raise DatasetError("Select the column that contains energy units.")
    for key in ("date", "year", "month", "region"):
        if mapping.get(key) and mapping[key] not in df.columns:
            raise DatasetError(f"Mapped column '{mapping[key]}' does not exist in the file.")

    report = {"rows_raw": int(len(df))}
    df = df.copy()
    before = len(df)
    df = df.drop_duplicates()
    report["exact_duplicates_removed"] = int(before - len(df))

    period, ts = _build_dates(df, mapping)
    units = pd.to_numeric(
        df[mapping["units"]].astype(str).str.replace(",", "", regex=False).str.strip(), errors="coerce"
    )
    region = (
        df[mapping["region"]].astype(str).str.strip().replace({"": np.nan, "nan": np.nan})
        if mapping.get("region") else pd.Series("All", index=df.index)
    )
    work = pd.DataFrame({"period": period, "ts": ts, "region": region, "units": units})

    report["invalid_dates_removed"] = int(work["period"].isna().sum())
    report["missing_region_removed"] = int(work["region"].isna().sum())
    work = work.dropna(subset=["period", "region"])

    report["negative_units_removed"] = int((work["units"] < 0).sum())
    work = work[~(work["units"] < 0)]
    report["missing_units"] = int(work["units"].isna().sum())

    # Sub-monthly data (several distinct timestamps in one month) is summed; conflicting
    # duplicate monthly rows (same region+month, same timestamp) are averaged.
    distinct_ts = work.groupby(["region", "period"])["ts"].nunique()
    sub_monthly = bool((distinct_ts > 1).any())
    if sub_monthly:
        grouped = work.groupby(["region", "period"], as_index=False)["units"].sum(min_count=1)
        report["frequency"] = "sub-monthly (aggregated to monthly totals)"
        report["conflicting_rows_averaged"] = 0
    else:
        counts = work.groupby(["region", "period"]).size()
        report["conflicting_rows_averaged"] = int((counts[counts > 1] - 1).sum())
        grouped = work.groupby(["region", "period"], as_index=False)["units"].mean()
        report["frequency"] = "monthly"

    # Re-index each region to a continuous monthly range and interpolate gaps.
    frames, imputed_total, outliers_total = [], 0, 0
    for name, g in grouped.groupby("region"):
        g = g.set_index("period").sort_index()
        full = pd.date_range(g.index.min(), g.index.max(), freq="MS")
        s = g["units"].reindex(full)
        missing = s.isna()
        s = s.interpolate(method="linear", limit_direction="both")
        imputed_total += int(missing.sum())
        q1, q3 = s.quantile([0.25, 0.75])
        iqr = q3 - q1
        outliers_total += int(((s < q1 - 1.5 * iqr) | (s > q3 + 1.5 * iqr)).sum()) if iqr > 0 else 0
        frames.append(pd.DataFrame({"region": name, "period": full, "units": s.values, "imputed": missing.values}))

    if not frames:
        raise DatasetError("No valid rows remain after cleaning. Check the column mapping.")
    out = pd.concat(frames, ignore_index=True).dropna(subset=["units"])
    if out.empty:
        raise DatasetError("The units column has no numeric values.")

    report.update(
        months_imputed=imputed_total,
        outliers_flagged=outliers_total,
        rows_clean=int(len(out)),
        regions=int(out["region"].nunique()),
        period_start=out["period"].min().strftime("%Y-%m"),
        period_end=out["period"].max().strftime("%Y-%m"),
        total_units=round(float(out["units"].sum()), 2),
    )
    return out, report
