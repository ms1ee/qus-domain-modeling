"""Prediction error metrics, model comparison, sensitivity and latent-period analyses."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple, Union

import numpy as np
import pandas as pd

from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma")


@dataclass
class PredictionError:
    """Mean squared and mean absolute prediction errors."""

    mean_squared_error: float
    mean_absolute_error: float


def compute_prediction_error(observed: Sequence[float], predicted: Sequence[float]) -> PredictionError:
    """Compute MSE and MAE between observed and predicted series."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    if obs.size == 0:
        raise ValueError("empty series")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("series contain non-finite values")
    diff = pred - obs
    return PredictionError(float(np.mean(diff ** 2)), float(np.mean(np.abs(diff))))


def r_squared(observed: Sequence[float], predicted: Sequence[float]) -> float:
    """Coefficient of determination; NaN when the observed series is constant."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    ss_res = float(np.sum((obs - pred) ** 2))
    ss_tot = float(np.sum((obs - obs.mean()) ** 2))
    if ss_tot == 0:
        return float("nan")
    return 1.0 - ss_res / ss_tot


def evaluate_models(
    observed: Mapping[str, Sequence[float]],
    predictions: Mapping[str, Mapping[str, Sequence[float]]],
) -> List[Dict[str, Any]]:
    """Compare models on the I and R series; the combined score is the mean of both."""
    rows: List[Dict[str, Any]] = []
    for name, pred in predictions.items():
        err_i = compute_prediction_error(observed["I"], pred["I"])
        err_r = compute_prediction_error(observed["R"], pred["R"])
        rows.append({
            "model": name,
            "mse_I": err_i.mean_squared_error,
            "mae_I": err_i.mean_absolute_error,
            "mse_R": err_r.mean_squared_error,
            "mae_R": err_r.mean_absolute_error,
            "mse": 0.5 * (err_i.mean_squared_error + err_r.mean_squared_error),
            "mae": 0.5 * (err_i.mean_absolute_error + err_r.mean_absolute_error),
            "r2_I": r_squared(observed["I"], pred["I"]),
            "r2_R": r_squared(observed["R"], pred["R"]),
        })
    return rows


def select_best_model(rows: Sequence[Dict[str, Any]]) -> str:
    """Return the model name with the smallest combined MSE."""
    if not rows:
        raise ValueError("no models to compare")
    return min(rows, key=lambda r: r["mse"])["model"]


def write_model_comparison(path: Union[str, Path], rows: Sequence[Dict[str, Any]], conclusion: str) -> Path:
    """Write the model comparison table and conclusion."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Model prediction error comparison", "=" * 33, ""]
    header = f"{'model':<10}{'MSE_I':>16}{'MAE_I':>14}{'MSE_R':>16}{'MAE_R':>14}{'MSE':>16}{'MAE':>14}{'R2_I':>10}"
    lines.append(header)
    for row in rows:
        lines.append(
            f"{row['model']:<10}{row['mse_I']:>16.4f}{row['mae_I']:>14.4f}"
            f"{row['mse_R']:>16.4f}{row['mae_R']:>14.4f}{row['mse']:>16.4f}"
            f"{row['mae']:>14.4f}{row['r2_I']:>10.4f}"
        )
    lines += ["", f"Conclusion: {conclusion}", ""]
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


# ---------------------------------------------------------------- sensitivity
def _seir_metrics(output: Mapping[str, np.ndarray], population: float) -> Dict[str, float]:
    peak_index = int(np.argmax(output["I"]))
    return {
        "peak_infectious": float(output["I"][peak_index]),
        "peak_day": float(peak_index),
        "final_infected": float(population - output["S"][-1]),
        "final_recovered": float(output["R"][-1]),
    }


def run_sensitivity_analysis(
    base_config: Mapping[str, Any] = SEIR_DEFAULTS,
    variation: float = 0.2,
    steps: int = 9,
) -> Tuple[pd.DataFrame, List[Dict[str, Any]]]:
    """One-at-a-time sensitivity of SEIR outputs to beta, sigma and gamma.

    Each parameter is varied from (1 - variation) to (1 + variation) times its base value.

    Returns:
        (table with one row per parameter value, summary list with elasticities).
    """
    if not 0 < variation < 1:
        raise ValueError("variation must be in (0, 1)")
    if int(steps) < 3:
        raise ValueError("steps must be at least 3")
    steps = int(steps)
    base_model = SEIRModel(dict(base_config))
    population = base_model.N
    base_params = {"beta": base_model.beta, "sigma": base_model.sigma, "gamma": base_model.gamma}
    base_metrics = _seir_metrics(base_model.run_simulation(), population)
    factors = np.linspace(-variation, variation, steps)

    rows: List[Dict[str, Any]] = []
    summary: List[Dict[str, Any]] = []
    for name in SENSITIVITY_PARAMETERS:
        values: Dict[float, Dict[str, float]] = {}
        for factor in factors:
            cfg = dict(base_config)
            value = base_params[name] * (1.0 + factor)
            cfg[name] = value
            metrics = _seir_metrics(SEIRModel(cfg).run_simulation(), population)
            values[round(float(factor), 10)] = metrics
            rows.append({
                "parameter": name,
                "relative_change": float(factor),
                "parameter_value": float(value),
                **metrics,
            })
        lo = values[round(float(-variation), 10)]
        hi = values[round(float(variation), 10)]
        for metric in ("peak_infectious", "final_infected"):
            base_value = base_metrics[metric]
            if base_value == 0:
                elasticity = float("nan")
            else:
                relative_output = (hi[metric] - lo[metric]) / base_value
                elasticity = relative_output / (2.0 * variation)
            summary.append({
                "parameter": name,
                "metric": metric,
                "base_value": base_params[name],
                "base_output": base_value,
                "elasticity": float(elasticity),
            })
    table = pd.DataFrame(rows)
    return table, summary


def write_sensitivity_summary(path: Union[str, Path], summary: Sequence[Dict[str, Any]], variation: float) -> Path:
    """Write the elasticity summary to a text file."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Sensitivity analysis summary (SEIR model)",
        "=" * 41,
        f"Variation of each parameter: +/-{variation * 100:.0f}% (one at a time)",
        "Elasticity = relative change of output / relative change of parameter",
        "",
        f"{'parameter':<10}{'metric':<18}{'base_value':>14}{'base_output':>16}{'elasticity':>14}",
    ]
    for item in summary:
        lines.append(
            f"{item['parameter']:<10}{item['metric']:<18}{item['base_value']:>14.6f}"
            f"{item['base_output']:>16.4f}{item['elasticity']:>14.4f}"
        )
    lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


# ----------------------------------------------------------- latent period
def compare_latent_period(base_config: Mapping[str, Any] = SEIR_DEFAULTS) -> Dict[str, Any]:
    """Compare SEIR runs with and without infectiousness during the latent period."""
    off_cfg = dict(base_config)
    off_cfg["infectious_during_latent"] = False
    on_cfg = dict(base_config)
    on_cfg["infectious_during_latent"] = True
    off = SEIRModel(off_cfg).run_simulation()
    on = SEIRModel(on_cfg).run_simulation()
    peak_off = int(np.argmax(off["I"]))
    peak_on = int(np.argmax(on["I"]))
    return {
        "peak_infectious_without_latent": float(off["I"][peak_off]),
        "peak_day_without_latent": peak_off,
        "peak_infectious_with_latent": float(on["I"][peak_on]),
        "peak_day_with_latent": peak_on,
        "peak_infectious_difference": float(on["I"][peak_on] - off["I"][peak_off]),
        "final_recovered_without_latent": float(off["R"][-1]),
        "final_recovered_with_latent": float(on["R"][-1]),
        "max_abs_infectious_difference": float(np.max(np.abs(on["I"] - off["I"]))),
    }


def write_latent_period_comparison(path: Union[str, Path], result: Mapping[str, Any]) -> Path:
    """Write the latent-period comparison to a text file."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Infectiousness during the incubation (latent) period",
        "=" * 52,
        f"Peak infectious without latent infectiousness: {result['peak_infectious_without_latent']:.4f}"
        f" (day {result['peak_day_without_latent']})",
        f"Peak infectious with latent infectiousness:    {result['peak_infectious_with_latent']:.4f}"
        f" (day {result['peak_day_with_latent']})",
        f"Peak difference (with - without): {result['peak_infectious_difference']:.4f}",
        f"Max absolute infectious difference over time: {result['max_abs_infectious_difference']:.4f}",
        f"Final recovered without: {result['final_recovered_without_latent']:.4f}",
        f"Final recovered with:    {result['final_recovered_with_latent']:.4f}",
        "",
    ]
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path
