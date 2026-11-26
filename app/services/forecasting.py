"""Monthly consumption forecasting with the MCEEMDAN-SE-LSTM hybrid (Algorithm A of the
base paper), trained alongside a plain LSTM (paper Case I) and naive baselines so every
reported metric is computed live on held-out data.

Adaptations to the project data (documented in README):
* Target granularity is monthly units (PPT input: Year, Month, State, Units) instead of
  hourly MW; weather inputs are not part of the PPT dataset, so calendar features
  (month sin/cos) stand in for the paper's social/temporal variables.
* Decomposition is causal: for each forecast at month t only data before t is decomposed.
  This prevents future information leaking into features, which the paper's whole-series
  decomposition would allow.
* Split per series is chronological 60/20/20 (train/validation/test), as in the paper.
"""
from __future__ import annotations

import json
import math
import os
import threading
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from app.models import VARIANT_LSTM, VARIANT_PROPOSED
from app.services.decomposition import causal_components, mceemdan, select_components

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

DEFAULT_PARAMS = {
    "window": 6,              # months of history fed to the LSTM
    "lookback": 36,           # months decomposed per forecast (bounds cost)
    "min_history": 12,        # minimum months before decomposition is trusted
    "n_imfs": 2,              # lowest-entropy IMFs kept (+ residue = 3 components, as in paper)
    "trials": 20,             # noise realisations for MCEEMDAN
    "noise_strength": 0.2,
    "hidden_units": 100,      # paper: 1 hidden layer, 100 nodes
    "epochs": 300,
    "batch_size": 32,
    "learning_rate": 0.001,   # Adam, MSE loss (paper)
    "patience": 30,
    "seed": 42,
    # "difference": predict the change from the last observed month (level-invariant, robust to
    # long-term growth). "level": predict the standardised level directly. Runs trained before
    # this option existed have no key and are treated as "level".
    "target_mode": "difference",
}
TARGET_MODES = ("difference", "level")
PARAM_LIMITS = {
    "window": (3, 24), "lookback": (12, 120), "min_history": (8, 60), "n_imfs": (1, 4),
    "trials": (5, 100), "noise_strength": (0.05, 1.0), "hidden_units": (8, 256),
    "epochs": (10, 3000), "batch_size": (4, 512), "learning_rate": (1e-5, 0.1),
    "patience": (5, 500), "seed": (0, 10_000),
}


class ForecastError(ValueError):
    pass


def validate_params(raw: dict) -> dict:
    params = dict(DEFAULT_PARAMS)
    for key, (lo, hi) in PARAM_LIMITS.items():
        if raw.get(key) in (None, ""):
            continue
        try:
            value = float(raw[key])
        except (TypeError, ValueError):
            raise ForecastError(f"'{key}' must be a number.") from None
        if not lo <= value <= hi:
            raise ForecastError(f"'{key}' must be between {lo} and {hi}.")
        params[key] = value if isinstance(DEFAULT_PARAMS[key], float) else int(value)
    if raw.get("target_mode") not in (None, ""):
        if raw["target_mode"] not in TARGET_MODES:
            raise ForecastError(f"'target_mode' must be one of {', '.join(TARGET_MODES)}.")
        params["target_mode"] = raw["target_mode"]
    if params["min_history"] < params["window"]:
        raise ForecastError("'min_history' must be at least the window size.")
    if params["lookback"] < params["min_history"]:
        raise ForecastError("'lookback' must be at least 'min_history'.")
    return params


# ---------------------------------------------------------------- feature construction
def month_features(periods: list[pd.Timestamp]) -> np.ndarray:
    months = np.array([p.month for p in periods], dtype=float)
    return np.stack([np.sin(2 * np.pi * months / 12), np.cos(2 * np.pi * months / 12)], axis=1)


def scale_stats(values: np.ndarray) -> tuple[float, float]:
    mean = float(np.mean(values))
    std = float(np.std(values))
    return mean, (std if std > 1e-6 else max(abs(mean), 1.0))


def is_difference(params: dict) -> bool:
    return params.get("target_mode", "level") == "difference"


def series_scale(values: np.ndarray, params: dict) -> tuple[float, float]:
    """(mean, scale) from history. In difference mode the scale is the spread of
    month-to-month changes, so targets are of order 1."""
    mean, std = scale_stats(values)
    if is_difference(params) and len(values) > 2:
        dstd = float(np.std(np.diff(values)))
        std = dstd if dstd > 1e-6 else std
    return mean, std


def reference(values: np.ndarray, t: int, mean: float, params: dict) -> float:
    """Value the target and inputs are expressed relative to."""
    return float(values[t - 1]) if is_difference(params) else mean


def window_features(
    values: np.ndarray, periods: list[pd.Timestamp], t: int, mean: float, std: float,
    params: dict, with_components: bool,
) -> np.ndarray:
    """Features for predicting values[t] using only values[:t]. Shape (window, F)."""
    w = params["window"]
    mean = reference(values, t, mean, params)
    units_z = ((values[t - w:t] - mean) / std)[:, None]
    cal = month_features(periods[t - w:t])
    if not with_components:
        return np.hstack([units_z, cal])
    comps = causal_components(
        values[:t], w, params["lookback"], params["n_imfs"], params["trials"],
        params["noise_strength"], params["seed"],
    )
    imfs = comps[:-1].T / std
    residue = ((comps[-1] - mean) / std)[:, None]
    return np.hstack([units_z, imfs, residue, cal])


@dataclass
class SampleSet:
    X_prop: list = field(default_factory=list)
    X_lstm: list = field(default_factory=list)
    y: list = field(default_factory=list)
    meta: list = field(default_factory=list)

    def arrays(self):
        return (np.asarray(self.X_prop, dtype="float32"), np.asarray(self.X_lstm, dtype="float32"),
                np.asarray(self.y, dtype="float32"))


def build_samples(series: dict[str, pd.Series], params: dict, progress=None) -> tuple[dict, dict]:
    start = params["min_history"]
    usable = {k: s for k, s in series.items() if len(s) - start >= 5}
    skipped = sorted(set(series) - set(usable))
    if not usable:
        raise ForecastError(
            f"No series has enough history. Each series needs at least {start + 5} consecutive months."
        )

    splits = {"train": SampleSet(), "val": SampleSet(), "test": SampleSet()}
    total = sum(len(s) - start for s in usable.values())
    done = 0
    for key, s in usable.items():
        values = s.values.astype(float)
        periods = list(s.index)
        targets = list(range(start, len(values)))
        n = len(targets)
        n_test = max(1, round(n * 0.2))
        n_val = max(1, round(n * 0.2))
        n_train = n - n_val - n_test
        mean, std = series_scale(values[: targets[n_train]], params)  # training portion only
        for i, t in enumerate(targets):
            split = "train" if i < n_train else "val" if i < n_train + n_val else "test"
            bucket = splits[split]
            ref = reference(values, t, mean, params)
            bucket.X_prop.append(window_features(values, periods, t, mean, std, params, True))
            bucket.X_lstm.append(window_features(values, periods, t, mean, std, params, False))
            bucket.y.append((values[t] - ref) / std)
            bucket.meta.append({
                "series": key, "period": periods[t].strftime("%Y-%m"), "ref": ref, "std": std,
                "actual": values[t], "prev": values[t - 1],
                "seasonal": values[t - 12] if t >= 12 else None,
            })
            done += 1
            if progress and (done % 10 == 0 or done == total):
                progress(done / total)
    summary = {
        "series_used": len(usable), "series_skipped": skipped,
        "samples": {k: len(v.y) for k, v in splits.items()},
    }
    return splits, summary


# ---------------------------------------------------------------- metrics
def regression_metrics(actual: np.ndarray, pred: np.ndarray) -> dict:
    actual, pred = np.asarray(actual, float), np.asarray(pred, float)
    err = pred - actual
    nz = actual != 0
    ss_res = float(np.sum(err ** 2))
    ss_tot = float(np.sum((actual - actual.mean()) ** 2))
    r = float(np.corrcoef(actual, pred)[0, 1]) if len(actual) > 1 and actual.std() and pred.std() else None
    return {
        "R": _round(r, 4),
        "R2": _round(1 - ss_res / ss_tot, 4) if ss_tot > 0 else None,
        "MAE": _round(float(np.mean(np.abs(err))), 3),
        "RMSE": _round(math.sqrt(float(np.mean(err ** 2))), 3),
        "MAPE": _round(float(np.mean(np.abs(err[nz]) / actual[nz]) * 100), 3) if nz.any() else None,
        "n": int(len(actual)),
    }


def _round(v, nd):
    return None if v is None or not np.isfinite(v) else round(v, nd)


# ---------------------------------------------------------------- training
def _keras():
    import keras  # imported lazily: TensorFlow start-up is slow
    return keras


def build_model(input_shape, params):
    keras = _keras()
    model = keras.Sequential([
        keras.Input(shape=input_shape),
        keras.layers.LSTM(params["hidden_units"]),
        keras.layers.Dense(1),
    ])
    model.compile(optimizer=keras.optimizers.Adam(learning_rate=params["learning_rate"]), loss="mse")
    return model


def fit_model(X_tr, y_tr, X_va, y_va, params, on_epoch=None):
    keras = _keras()
    keras.utils.set_random_seed(params["seed"])
    model = build_model(X_tr.shape[1:], params)

    class Progress(keras.callbacks.Callback):
        def on_epoch_end(self, epoch, logs=None):
            if on_epoch:
                on_epoch(epoch + 1, logs or {})

    history = model.fit(
        X_tr, y_tr, validation_data=(X_va, y_va), epochs=params["epochs"],
        batch_size=params["batch_size"], shuffle=True, verbose=0,
        callbacks=[
            keras.callbacks.EarlyStopping(monitor="val_loss", patience=params["patience"], restore_best_weights=True),
            Progress(),
        ],
    )
    return model, {k: [round(float(v), 6) for v in vals] for k, vals in history.history.items()}


def _inverse(pred_z: np.ndarray, meta: list) -> np.ndarray:
    return np.array([max(0.0, p * m["std"] + m["ref"]) for p, m in zip(pred_z, meta)])


def train(series: dict[str, pd.Series], params: dict, artifact_dir: Path, report) -> dict:
    """Full pipeline. `report(stage, progress_pct, message=None)` streams status to the UI."""
    report("Decomposing series (MCEEMDAN) and selecting IMFs (Shannon entropy)", 5, "Building leakage-free samples")
    splits, data_summary = build_samples(series, params, progress=lambda f: report(None, 5 + int(f * 45)))
    (Xp_tr, Xl_tr, y_tr), (Xp_va, Xl_va, y_va), (Xp_te, Xl_te, y_te) = (
        splits[s].arrays() for s in ("train", "val", "test")
    )
    report(None, 50, f"Samples - train {len(y_tr)}, validation {len(y_va)}, test {len(y_te)}")

    def epoch_reporter(base, span, label):
        def cb(epoch, logs):
            if epoch % 10 == 0 or epoch == 1:
                pct = base + int(span * min(1.0, epoch / params["epochs"]))
                report(None, pct, f"{label} epoch {epoch}: loss={logs.get('loss', 0):.4f} val_loss={logs.get('val_loss', 0):.4f}")
        return cb

    report("Training MCEEMDAN-SE-LSTM", 52)
    prop_model, prop_hist = fit_model(Xp_tr, y_tr, Xp_va, y_va, params, epoch_reporter(52, 22, "Hybrid"))
    report("Training LSTM baseline (paper Case I)", 75)
    lstm_model, lstm_hist = fit_model(Xl_tr, y_tr, Xl_va, y_va, params, epoch_reporter(75, 15, "LSTM"))

    report("Evaluating on held-out test months", 92)
    meta = splits["test"].meta
    actual = np.array([m["actual"] for m in meta])
    pred_prop = _inverse(prop_model.predict(Xp_te, verbose=0).ravel(), meta)
    pred_lstm = _inverse(lstm_model.predict(Xl_te, verbose=0).ravel(), meta)
    pred_persist = np.array([m["prev"] for m in meta])
    pred_seasonal = np.array([m["seasonal"] if m["seasonal"] is not None else m["prev"] for m in meta])

    metrics = {
        VARIANT_PROPOSED: regression_metrics(actual, pred_prop),
        VARIANT_LSTM: regression_metrics(actual, pred_lstm),
        "persistence": regression_metrics(actual, pred_persist),
        "seasonal_naive": regression_metrics(actual, pred_seasonal),
    }
    seasonal_fallbacks = sum(1 for m in meta if m["seasonal"] is None)

    artifact_dir.mkdir(parents=True, exist_ok=True)
    prop_model.save(artifact_dir / "proposed.keras")
    lstm_model.save(artifact_dir / "lstm.keras")
    (artifact_dir / "params.json").write_text(json.dumps(params, indent=2))

    return {
        "metrics": metrics,
        "history": {VARIANT_PROPOSED: prop_hist, VARIANT_LSTM: lstm_hist},
        "test_samples": _test_samples(meta, actual, pred_prop, pred_lstm, pred_persist),
        "entropy_report": entropy_report(series, params),
        "data_summary": {**data_summary, "seasonal_naive_fallbacks": seasonal_fallbacks},
    }


def _test_samples(meta, actual, pred_prop, pred_lstm, pred_persist, max_series=4, max_points=600):
    by_series: dict[str, list[int]] = {}
    for i, m in enumerate(meta):
        by_series.setdefault(m["series"], []).append(i)
    top = sorted(by_series, key=lambda k: len(by_series[k]), reverse=True)[:max_series]
    series_out = [
        {
            "series": key,
            "periods": [meta[i]["period"] for i in by_series[key]],
            "actual": [round(float(actual[i]), 2) for i in by_series[key]],
            VARIANT_PROPOSED: [round(float(pred_prop[i]), 2) for i in by_series[key]],
            VARIANT_LSTM: [round(float(pred_lstm[i]), 2) for i in by_series[key]],
            "persistence": [round(float(pred_persist[i]), 2) for i in by_series[key]],
        }
        for key in top
    ]
    idx = np.linspace(0, len(actual) - 1, min(len(actual), max_points)).astype(int)
    scatter = [{"x": round(float(actual[i]), 2), "y": round(float(pred_prop[i]), 2)} for i in idx]
    return {"series": series_out, "scatter": scatter}


def entropy_report(series: dict[str, pd.Series], params: dict, max_series: int = 6) -> list:
    """Paper Table 2 / Fig. 5 equivalent: full-history decomposition of a few series."""
    out = []
    for key, s in sorted(series.items(), key=lambda kv: -len(kv[1]))[:max_series]:
        values = s.values.astype(float)[-max(params["lookback"], 24):]
        decomp = mceemdan(values, trials=params["trials"], noise_strength=params["noise_strength"], seed=params["seed"])
        sel = select_components(decomp, n_imfs=params["n_imfs"])
        out.append({
            "series": key,
            "periods": [p.strftime("%Y-%m") for p in s.index[-len(values):]],
            "original": [round(float(v), 2) for v in values],
            "components": [[round(float(v), 3) for v in c] for c in decomp.components],
            "report": sel["report"],
        })
    return out


# ---------------------------------------------------------------- inference
_model_cache: dict[str, object] = {}
_model_lock = threading.Lock()


def load_model(path: Path):
    key = str(path)
    with _model_lock:
        if key not in _model_cache:
            if not path.exists():
                raise ForecastError("Model files are missing. Ask an administrator to retrain the model.")
            _model_cache[key] = _keras().models.load_model(path)
        return _model_cache[key]


def forget_models(artifact_dir: str) -> None:
    with _model_lock:
        for key in [k for k in _model_cache if k.startswith(artifact_dir)]:
            del _model_cache[key]


def forecast_next(series: pd.Series, artifact_dir: Path, params: dict) -> dict:
    """Predict the month after the last observation of a continuous monthly series."""
    values = series.values.astype(float)
    periods = list(series.index)
    n, w = len(values), params["window"]
    if n < w:
        raise ForecastError(f"At least {w} months of readings are needed to forecast (you have {n}).")

    use_proposed = n >= params["min_history"]
    variant = VARIANT_PROPOSED if use_proposed else VARIANT_LSTM
    mean, std = series_scale(values, params)
    X = window_features(values, periods, n, mean, std, params, use_proposed)[None, ...].astype("float32")
    model = load_model(artifact_dir / ("proposed.keras" if use_proposed else "lstm.keras"))
    with _model_lock:
        z = float(model.predict(X, verbose=0).ravel()[0])
    predicted = max(0.0, z * std + reference(values, n, mean, params))

    decomposition = {}
    if use_proposed:
        seg = values[-params["lookback"]:]
        sel = select_components(
            mceemdan(seg, trials=params["trials"], noise_strength=params["noise_strength"], seed=params["seed"]),
            n_imfs=params["n_imfs"],
        )
        decomposition = {"chosen_imfs": sel["chosen_imfs"], "report": sel["report"]}
    return {
        "variant": variant,
        "predicted_units": predicted,
        "target_period": (periods[-1] + pd.DateOffset(months=1)).date(),
        "decomposition": decomposition,
        "history_months": n,
        "needs_for_hybrid": max(0, params["min_history"] - n),
    }
