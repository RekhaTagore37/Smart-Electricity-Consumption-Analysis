"""Two-step upload: inspect (detect columns + preview) then import with a confirmed mapping."""
from __future__ import annotations

import re
import uuid
from pathlib import Path

from flask import current_app
from werkzeug.datastructures import FileStorage

from app.extensions import db
from app.models import Dataset, DatasetRecord, MeterReading
from app.services import preprocessing
from app.services.preprocessing import DatasetError

TOKEN_RE = re.compile(r"^[0-9a-f]{32}\.(csv|xlsx)$")


def save_upload(file: FileStorage) -> str:
    if not file or not file.filename:
        raise DatasetError("Choose a CSV or Excel (.xlsx) file to upload.")
    ext = Path(file.filename).suffix.lower()
    if ext not in current_app.config["ALLOWED_UPLOAD_EXTENSIONS"]:
        raise DatasetError("Only .csv and .xlsx files are supported.")
    token = f"{uuid.uuid4().hex}{ext}"
    upload_dir = Path(current_app.config["UPLOAD_DIR"])
    upload_dir.mkdir(parents=True, exist_ok=True)
    file.save(upload_dir / token)
    return token


def upload_path(token: str) -> Path:
    if not token or not TOKEN_RE.match(token):
        raise DatasetError("Upload session is invalid. Please upload the file again.")
    path = Path(current_app.config["UPLOAD_DIR"]) / token
    if not path.exists():
        raise DatasetError("Uploaded file has expired. Please upload it again.")
    return path


def inspect_upload(file: FileStorage) -> dict:
    token = save_upload(file)
    try:
        info = preprocessing.inspect(upload_path(token))
    except DatasetError:
        upload_path(token).unlink(missing_ok=True)
        raise
    return {"token": token, "filename": file.filename, **info}


def import_dataset(token: str, name: str, original_filename: str, mapping: dict, user_id: int) -> Dataset:
    name = (name or "").strip()
    if not 2 <= len(name) <= 120:
        raise DatasetError("Dataset name must be 2–120 characters.")
    if Dataset.query.filter_by(name=name).first():
        raise DatasetError("A dataset with this name already exists.")

    path = upload_path(token)
    df = preprocessing.read_table(path)
    mapping = {k: (v or None) for k, v in mapping.items() if k in preprocessing.CANDIDATES}
    clean, report = preprocessing.clean(df, mapping)

    dataset = Dataset(
        name=name, original_filename=(original_filename or path.name)[:255], stored_filename=path.name,
        uploaded_by=user_id, column_mapping=mapping, summary=report, row_count=report["rows_clean"],
        region_count=report["regions"], period_start=clean["period"].min().date(),
        period_end=clean["period"].max().date(),
    )
    db.session.add(dataset)
    db.session.flush()
    db.session.execute(
        DatasetRecord.__table__.insert(),
        [
            {"dataset_id": dataset.id, "region": str(r.region)[:120], "period": r.period.date(),
             "units": float(r.units), "imputed": bool(r.imputed)}
            for r in clean.itertuples(index=False)
        ],
    )
    db.session.commit()
    return dataset


def delete_dataset(dataset: Dataset) -> None:
    path = Path(current_app.config["UPLOAD_DIR"]) / dataset.stored_filename
    db.session.delete(dataset)
    db.session.commit()
    path.unlink(missing_ok=True)


def import_readings(household, file: FileStorage) -> dict:
    """Household CSV/XLSX import (Month/Date + Units). Existing months are updated."""
    token = save_upload(file)
    path = upload_path(token)
    try:
        df = preprocessing.read_table(path)
        mapping = preprocessing.detect_mapping(list(df.columns))
        mapping["region"] = None
        clean, report = preprocessing.clean(df, mapping)
    finally:
        path.unlink(missing_ok=True)

    existing = {r.period: r for r in household.readings}
    created = updated = 0
    for row in clean.itertuples(index=False):
        if row.imputed:
            continue  # only store months that were actually present in the file
        period = row.period.date()
        if period in existing:
            existing[period].units = float(row.units)
            existing[period].source = "import"
            updated += 1
        else:
            db.session.add(MeterReading(household=household, period=period, units=float(row.units), source="import"))
            created += 1
    db.session.commit()
    return {"created": created, "updated": updated, "report": report}
