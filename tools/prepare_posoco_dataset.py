"""Convert the Kaggle "India's Electricity Consumption Dataset" (POSOCO daily, wide format:
one column per state, values in Mega Units) into the app's long monthly format:
Year, Month, State, Units.

Monthly units = mean of the available daily values x days in the month. Using the mean
(instead of a plain sum) avoids under-counting months that have missing days. Months with
fewer than MIN_DAYS observed days are omitted; the app's cleaning step then interpolates
them and flags them as imputed.

Usage:
    python tools/prepare_posoco_dataset.py <input.csv> <output.csv>
"""
import sys
from pathlib import Path

import pandas as pd

MIN_DAYS = 15
# Not states/UTs: the all-India total, a utility company and a single industrial consumer.
EXCLUDE = {"Total Consumption", "DVC", "Essar steel"}
STATE_NAMES = {  # expand abbreviations used in the source file
    "DD": "Daman and Diu", "DNH": "Dadra and Nagar Haveli", "HP": "Himachal Pradesh",
    "J&K": "Jammu and Kashmir", "MP": "Madhya Pradesh", "UP": "Uttar Pradesh", "Pondy": "Puducherry",
}


def convert(src: Path) -> tuple[pd.DataFrame, dict]:
    df = pd.read_csv(src)
    df = df.drop(columns=[c for c in df.columns if c.startswith("Unnamed")])
    df["Dates"] = pd.to_datetime(df["Dates"], errors="coerce")
    df = df.dropna(subset=["Dates"]).drop_duplicates(subset="Dates")

    states = [c for c in df.columns if c != "Dates" and c not in EXCLUDE]
    long = df.melt(id_vars="Dates", value_vars=states, var_name="State", value_name="mu")
    long["mu"] = pd.to_numeric(long["mu"], errors="coerce")
    long = long[long["mu"] > 0].dropna(subset=["mu"])
    long["period"] = long["Dates"].dt.to_period("M")

    g = long.groupby(["State", "period"])["mu"].agg(["mean", "count"]).reset_index()
    kept = g[g["count"] >= MIN_DAYS].copy()
    kept["Units"] = (kept["mean"] * kept["period"].dt.days_in_month).round(2)
    kept["Year"] = kept["period"].dt.year
    kept["Month"] = kept["period"].dt.month
    kept["State"] = kept["State"].replace(STATE_NAMES)

    report = {
        "daily_rows": len(df), "states": len(states), "excluded_columns": sorted(EXCLUDE & set(df.columns)),
        "months_kept": len(kept), "months_dropped_lt_min_days": int((g["count"] < MIN_DAYS).sum()),
    }
    return kept[["Year", "Month", "State", "Units"]].sort_values(["State", "Year", "Month"]), report


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    out, rep = convert(Path(sys.argv[1]))
    Path(sys.argv[2]).parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(sys.argv[2], index=False)
    print(rep)
