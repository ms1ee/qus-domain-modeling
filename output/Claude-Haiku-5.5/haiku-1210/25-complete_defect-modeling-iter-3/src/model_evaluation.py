"""Model evaluation: prediction error metrics, sensitivity analysis, latent-period comparison."""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from models.numerics import check_nonnegative, merge_config
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULT_CONFIG
from models.seir_model import SEIRModel

DEFAULT_SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma")
DEFAULT_PERTURBATIONS = (-0.2, -0.1, 0.0, 0.1, 0.2)


@dataclass
class PredictionMetric:
    """Prediction error of one model on one observed series."""

    model_name: str
    mse: float
    mae: float
    r_squared: Optional[float] = None


@dataclass
class LatentPeriodComparison:
    """Epidemic outcome with or without infectiousness during the latent period."""

    includes_latent_infectiousness: bool
    peak_infected: float
    final_epidemic_size: float
    latent_infectiousness: float


def compute_mse_mae(observed, predicted):
    """Return (MSE, MAE) between observed and predicted arrays."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same length")
    if obs.size == 0:
        raise ValueError("cannot compute errors for empty series")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("series contain non-finite values")
    error = pred - obs
    return float(np.mean(error ** 2)), float(np.mean(np.abs(error)))


def r_squared(observed, predicted):
    """Coefficient of determination; None when the observed series is constant."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    ss_tot = float(np.sum((obs - obs.mean()) ** 2))
    if ss_tot == 0.0:
        return None
    return 1.0 - float(np.sum((obs - pred) ** 2)) / ss_tot


def compute_prediction_metric(model_name, observed, predicted):
    """Build a PredictionMetric including R-squared."""
    mse, mae = compute_mse_mae(observed, predicted)
    return PredictionMetric(model_name, mse, mae, r_squared(observed, predicted))


def _seir_outputs(config):
    """Return (peak infected, final epidemic size = final cumulative removed)."""
    result = SEIRModel(config).run_simulation()
    return float(np.max(result["I"])), float(result["R"][-1])


def sensitivity_analysis(base_config=None, parameters=DEFAULT_SENSITIVITY_PARAMETERS,
                         perturbations=DEFAULT_PERTURBATIONS):
    """Perturb each parameter by the given relative amounts and record the outcomes.

    Returns a list of row dicts with keys parameter, perturbation_percent,
    parameter_value, peak_infected and final_epidemic_size.
    """
    base = merge_config(SEIR_DEFAULT_CONFIG, base_config)
    rows = []
    for name in parameters:
        if name not in base:
            raise ValueError(f"unknown SEIR parameter {name!r}")
        base_value = check_nonnegative(name, base[name])
        for pct in perturbations:
            cfg = dict(base)
            cfg[name] = base_value * (1.0 + pct)
            peak, final = _seir_outputs(cfg)
            rows.append({
                "parameter": name,
                "perturbation_percent": round(pct * 100.0, 6),
                "parameter_value": cfg[name],
                "peak_infected": peak,
                "final_epidemic_size": final,
            })
    return rows


def sensitivity_indices(base_config=None, parameters=DEFAULT_SENSITIVITY_PARAMETERS, delta=0.1):
    """Normalised (elasticity) sensitivity indices using a central difference of +/- delta.

    Returns {parameter: {"peak": index, "final": index}}; NaN if the baseline output is zero.
    """
    base = merge_config(SEIR_DEFAULT_CONFIG, base_config)
    base_peak, base_final = _seir_outputs(base)
    indices = {}
    for name in parameters:
        value = check_nonnegative(name, base[name])
        low = dict(base)
        high = dict(base)
        low[name] = value * (1.0 - delta)
        high[name] = value * (1.0 + delta)
        low_peak, low_final = _seir_outputs(low)
        high_peak, high_final = _seir_outputs(high)
        indices[name] = {
            "peak": _elasticity(high_peak, low_peak, base_peak, delta),
            "final": _elasticity(high_final, low_final, base_final, delta),
        }
    return indices


def _elasticity(y_high, y_low, y_base, delta):
    """Normalised sensitivity (dY/Y)/(dP/P) by central difference."""
    if y_base == 0.0:
        return float("nan")
    return (y_high - y_low) / (2.0 * delta * y_base)


def compare_latent_infectiousness(base_config=None, latent_factor=1.0):
    """Compare SEIR outcomes without (factor 0) and with (factor) latent infectiousness."""
    base = merge_config(SEIR_DEFAULT_CONFIG, base_config)
    rows = []
    for factor in (0.0, float(latent_factor)):
        cfg = dict(base)
        cfg["latent_infectiousness"] = factor
        peak, final = _seir_outputs(cfg)
        rows.append(LatentPeriodComparison(factor > 0, peak, final, factor))
    return rows


def write_sensitivity_csv(rows, path):
    """Write sensitivity rows to a CSV file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(path, index=False, float_format="%.6g")
    return path


def write_sensitivity_summary(path, indices, delta=0.1):
    """Write the sensitivity indices as a readable summary."""
    lines = [
        "Sensitivity analysis summary (SEIR model)",
        f"Normalised sensitivity index: (dY/Y)/(dP/P), central difference with delta = {delta}",
        "",
    ]
    for name, values in indices.items():
        lines.append(f"{name}: peak infected index = {values['peak']:.4f}, "
                     f"final epidemic size index = {values['final']:.4f}")
    ranked = sorted(indices.items(), key=lambda kv: abs(kv[1]["final"])
                    if not np.isnan(kv[1]["final"]) else -1.0, reverse=True)
    if ranked:
        lines.append("")
        lines.append("Most influential parameter on final epidemic size: " + ranked[0][0])
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_model_comparison(path, metrics):
    """Write MSE, MAE and R-squared of every model prediction to a text file."""
    lines = ["Model prediction comparison", "", f"{'Model':<28}{'MSE':>16}{'MAE':>16}{'R^2':>12}"]
    for metric in metrics:
        r2 = "n/a" if metric.r_squared is None else f"{metric.r_squared:.4f}"
        lines.append(f"{metric.model_name:<28}{metric.mse:>16.4f}{metric.mae:>16.4f}{r2:>12}")
    if metrics:
        infected = [m for m in metrics if "(infected)" in m.model_name]
        if infected:
            best = min(infected, key=lambda m: m.mse)
            lines.append("")
            lines.append(f"Best model on infected series (lowest MSE): {best.model_name}")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_latent_comparison(path, rows):
    """Write the latent-period infectiousness comparison to a text file."""
    lines = ["Latent period infectiousness comparison (SEIR model)", "",
             f"{'Latent infectiousness':<26}{'Peak infected':>16}{'Final epidemic size':>24}"]
    for row in rows:
        label = "with (factor=%.2f)" % row.latent_infectiousness if row.includes_latent_infectiousness \
            else "without (factor=0)"
        lines.append(f"{label:<26}{row.peak_infected:>16.4f}{row.final_epidemic_size:>24.4f}")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
