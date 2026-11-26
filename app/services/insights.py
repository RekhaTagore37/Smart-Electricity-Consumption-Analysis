"""Threshold classification, alerts and personalised, data-derived energy insights."""
from __future__ import annotations

import pandas as pd
from flask import current_app

LEVEL_SAFE, LEVEL_APPROACHING, LEVEL_EXCEEDED = "safe", "approaching", "exceeded"

CATEGORY_TIPS = {
    "cooling": "Set the AC to 24–26 °C and clean filters monthly; each degree lower adds noticeably to consumption.",
    "refrigeration": "Keep the refrigerator away from heat sources, check door seals and avoid frequent door opening.",
    "fan": "Switch fans off in empty rooms; BLDC fans use far less power than conventional ones.",
    "lighting": "Replace remaining incandescent/CFL bulbs with LEDs and use daylight where possible.",
    "heating": "Limit geyser heating time with a timer and keep the thermostat moderate.",
    "kitchen": "Use lids while cooking and batch microwave/induction use to cut running time.",
    "laundry": "Run full loads and prefer cold-water wash cycles.",
    "entertainment": "Turn TVs and set-top boxes off at the plug instead of leaving them on standby.",
    "computing": "Enable sleep mode and switch off desktops and peripherals when idle.",
    "pump": "Run the water pump only until the tank fills; a float switch prevents overflow and waste.",
    "other": "Review how long this appliance runs each day and switch it off when not needed.",
}


def classify(predicted: float, threshold: float) -> str:
    if predicted >= threshold:
        return LEVEL_EXCEEDED
    if predicted >= threshold * current_app.config["WARNING_RATIO"]:
        return LEVEL_APPROACHING
    return LEVEL_SAFE


def alert_content(level: str, predicted: float, threshold: float, period_label: str) -> tuple[str, str] | None:
    remaining = threshold - predicted
    if level == LEVEL_EXCEEDED:
        return (
            f"Forecast exceeds {threshold:g} units for {period_label}",
            f"Predicted consumption is {predicted:.1f} units, {abs(remaining):.1f} units above your "
            f"{threshold:g}-unit limit. Reduce usage of high-consumption appliances to stay within the limit.",
        )
    if level == LEVEL_APPROACHING:
        return (
            f"Approaching the {threshold:g}-unit limit for {period_label}",
            f"Predicted consumption is {predicted:.1f} units — only {remaining:.1f} units below your limit.",
        )
    return None


def build_insights(history: pd.Series, predicted: float, threshold: float, appliances: list) -> list[dict]:
    """Every insight is computed from the household's own readings or appliance inventory."""
    out = []
    values = history.values
    last = float(values[-1])

    change = (predicted - last) / last * 100 if last > 0 else None
    if change is not None:
        kind = "warning" if change > 15 else "success" if change < -5 else "info"
        out.append({
            "type": kind, "title": "Compared with last month",
            "text": f"Forecast is {abs(change):.1f}% {'higher' if change >= 0 else 'lower'} than "
                    f"{history.index[-1]:%b %Y} ({last:.1f} units).",
        })

    if len(values) >= 3:
        avg3 = float(values[-3:].mean())
        if avg3 > 0 and predicted > avg3 * 1.15:
            out.append({
                "type": "warning", "title": "Unusual increase",
                "text": f"Forecast is {((predicted / avg3) - 1) * 100:.1f}% above your 3-month average of {avg3:.1f} units.",
            })

    if len(values) >= 12:
        same_month = float(values[-12])
        if same_month > 0:
            yoy = (predicted - same_month) / same_month * 100
            out.append({
                "type": "info", "title": "Same month last year",
                "text": f"{history.index[-12]:%b %Y} used {same_month:.1f} units; forecast is "
                        f"{abs(yoy):.1f}% {'higher' if yoy >= 0 else 'lower'}.",
            })

    remaining = threshold - predicted
    if remaining >= 0:
        out.append({
            "type": "success", "title": "Units remaining",
            "text": f"{remaining:.1f} units of headroom before the {threshold:g}-unit limit "
                    f"(about {remaining / 30:.1f} units/day).",
        })

    ranked = sorted(appliances, key=lambda a: a.monthly_kwh, reverse=True)
    total_kwh = sum(a.monthly_kwh for a in ranked)
    if ranked and total_kwh > 0:
        top = ranked[0]
        share = top.monthly_kwh / total_kwh * 100
        out.append({
            "type": "info", "title": f"Highest consumer: {top.name}",
            "text": f"Estimated {top.monthly_kwh:.1f} kWh/month ({share:.0f}% of your appliance inventory). "
                    + CATEGORY_TIPS.get(top.category, CATEGORY_TIPS["other"]),
        })
        if remaining < 0:
            per_hour = top.watts * top.quantity / 1000 * max(top.days_per_month, 1)
            hours = abs(remaining) / per_hour if per_hour else None
            if hours and hours <= top.hours_per_day:
                out.append({
                    "type": "warning", "title": "How to get back under the limit",
                    "text": f"Using {top.name} about {hours:.1f} fewer hours per day would save roughly "
                            f"{abs(remaining):.1f} units this month.",
                })
        for a in ranked[1:3]:
            out.append({"type": "tip", "title": f"Tip for {a.name}", "text": CATEGORY_TIPS.get(a.category, CATEGORY_TIPS["other"])})
    elif not appliances:
        out.append({
            "type": "tip", "title": "Add your appliances",
            "text": "Add appliances to see which ones drive your consumption and get targeted saving tips.",
        })
    return out
