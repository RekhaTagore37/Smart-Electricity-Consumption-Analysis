"""Server-side input validation helpers. Each raises ValidationError with a user-facing message."""
from __future__ import annotations

import re
from datetime import date

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PERIOD_RE = re.compile(r"^(\d{4})-(\d{2})$")


class ValidationError(ValueError):
    def __init__(self, message: str, field: str | None = None):
        super().__init__(message)
        self.field = field


def text(data: dict, key: str, label: str, min_len: int = 1, max_len: int = 120, required: bool = True) -> str | None:
    value = (data.get(key) or "").strip() if isinstance(data.get(key), (str, type(None))) else str(data.get(key)).strip()
    if not value:
        if required:
            raise ValidationError(f"{label} is required.", key)
        return None
    if not min_len <= len(value) <= max_len:
        raise ValidationError(f"{label} must be {min_len}–{max_len} characters.", key)
    return value


def number(data: dict, key: str, label: str, lo: float | None = None, hi: float | None = None,
           integer: bool = False, required: bool = True, default=None):
    raw = data.get(key)
    if raw in (None, ""):
        if required:
            raise ValidationError(f"{label} is required.", key)
        return default
    try:
        value = int(raw) if integer else float(raw)
    except (TypeError, ValueError):
        raise ValidationError(f"{label} must be a {'whole ' if integer else ''}number.", key) from None
    if value != value or value in (float("inf"), float("-inf")):
        raise ValidationError(f"{label} must be a finite number.", key)
    if lo is not None and value < lo:
        raise ValidationError(f"{label} must be at least {lo:g}.", key)
    if hi is not None and value > hi:
        raise ValidationError(f"{label} must be at most {hi:g}.", key)
    return value


def email(data: dict, key: str = "email") -> str:
    value = text(data, key, "Email", 5, 255).lower()
    if not EMAIL_RE.match(value):
        raise ValidationError("Enter a valid email address.", key)
    return value


def password(data: dict, key: str = "password") -> str:
    value = data.get(key) or ""
    if len(value) < 8:
        raise ValidationError("Password must be at least 8 characters.", key)
    if len(value) > 128:
        raise ValidationError("Password must be at most 128 characters.", key)
    if not (re.search(r"[A-Za-z]", value) and re.search(r"\d", value)):
        raise ValidationError("Password must contain letters and numbers.", key)
    return value


def period(data: dict, key: str = "period", allow_future: bool = False) -> date:
    raw = (data.get(key) or "").strip()
    m = PERIOD_RE.match(raw)
    if not m or not 1 <= int(m.group(2)) <= 12:
        raise ValidationError("Month must be in YYYY-MM format.", key)
    value = date(int(m.group(1)), int(m.group(2)), 1)
    if value.year < 1990:
        raise ValidationError("Month is too far in the past.", key)
    today = date.today()
    if not allow_future and value > date(today.year, today.month, 1):
        raise ValidationError("Month cannot be in the future.", key)
    return value


def choice(data: dict, key: str, label: str, options, default=None) -> str:
    value = data.get(key, default)
    if value not in options:
        raise ValidationError(f"Choose a valid {label.lower()}.", key)
    return value
