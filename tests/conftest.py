"""Shared fixtures. Synthetic series here are TEST FIXTURES only — they are never shipped
as project data or used to report model performance."""
import io

import numpy as np
import pandas as pd
import pytest

from app import create_app
from app.extensions import db as _db
from app.models import ROLE_ADMIN, Household, MeterReading, User


@pytest.fixture()
def app(tmp_path):
    app = create_app("testing")
    app.config.update(UPLOAD_DIR=tmp_path / "uploads", MODEL_DIR=tmp_path / "models")
    (tmp_path / "uploads").mkdir()
    with app.app_context():
        yield app
        _db.session.remove()
        _db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def make_user(email="user@example.com", password="secret123", role="user", name="Test User"):
    user = User(name=name, email=email, role=role)
    user.set_password(password)
    _db.session.add(user)
    _db.session.flush()
    _db.session.add(Household(user_id=user.id, name="My Home", state="Telangana", threshold_units=200))
    _db.session.commit()
    return user


def login(client, email="user@example.com", password="secret123"):
    return client.post("/login", data={"email": email, "password": password}, follow_redirects=False)


@pytest.fixture()
def user(app):
    return make_user()


@pytest.fixture()
def admin(app):
    return make_user("admin@example.com", "admin1234", ROLE_ADMIN, "Admin")


@pytest.fixture()
def user_client(client, user):
    login(client)
    return client


@pytest.fixture()
def admin_client(client, admin):
    login(client, "admin@example.com", "admin1234")
    return client


def seasonal_frame(regions=3, months=48, seed=0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for r in range(regions):
        base = 150 + 30 * r
        for i, p in enumerate(pd.date_range("2020-01-01", periods=months, freq="MS")):
            units = base + 40 * np.sin(2 * np.pi * (p.month - 3) / 12) + 0.6 * i + rng.normal(0, 6)
            rows.append({"Year": p.year, "Month": p.strftime("%b"), "State": f"Region {r + 1}", "Energy units": round(units, 2)})
    return pd.DataFrame(rows)


def csv_bytes(df: pd.DataFrame) -> io.BytesIO:
    return io.BytesIO(df.to_csv(index=False).encode())


def add_readings(household: Household, months: int, start="2023-01-01"):
    for i, p in enumerate(pd.date_range(start, periods=months, freq="MS")):
        _db.session.add(MeterReading(household=household, period=p.date(),
                                     units=150 + 35 * np.sin(2 * np.pi * (p.month - 3) / 12) + i))
    _db.session.commit()
