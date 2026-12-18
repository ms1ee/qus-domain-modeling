"""Model evaluation: prediction error metrics, parameter sensitivity and latent-period comparison."""

from __future__ import annotations

import logging
from typing import Any, Dict, Mapping, Optional

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)

SEIR_SENSITIVE_PARAMETERS = ("beta", "sigma", "gamma", "r")


def compute_error_metrics(observed: np.ndarray, predicted: np.ndarray) -> Dict[str, float]:
    """Compute MSE, MAE and RMSE between observed and predicted series.

    Non-finite pairs are ignored.

    Raises:
        ValueError: if the shapes differ or no finite pair exists.
    """
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same shape")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not np.any(mask):
        raise ValueError("no finite observation/prediction pairs")
    diff = pred[mask] - obs[mask]
    mse = float(np.mean(diff ** 2))
    return {
        "MSE": mse,
        "MAE": float(np.mean(np.abs(diff))),
        "RMSE": float(np.sqrt(mse)),
        "n": int(mask.sum()),
    }


def persistence_forecast(series: np.ndarray) -> np.ndarray:
    """Naive baseline: the prediction for day t is the observed value on day t-1."""
    arr = np.asarray(series, dtype=float)
    pred = np.empty_like(arr)
    pred[0] = arr[0]
    pred[1:] = arr[:-1]
    return pred


def evaluate_models(
    data: Mapping[str, Any],
    sir_fit: Mapping[str, Any],
    seir_fit: Mapping[str, Any],
) -> Dict[str, Dict[str, Dict[str, float]]]:
    """Compare prediction accuracy of SIR, SEIR and a persistence baseline.

    Returns:
        {model_name: {"I": metrics, "R": metrics}} with MSE, MAE, RMSE.
    """
    obs_I = np.asarray(data["I"], dtype=float)
    obs_R = np.asarray(data["R"], dtype=float)

    def column(fit: Mapping[str, Any], state: str) -> np.ndarray:
        names = list(fit["state_names"])
        return np.asarray(fit["trajectory"])[:, names.index(state)]

    candidates = {
        "SIR": (column(sir_fit, "I"), column(sir_fit, "R")),
        "SEIR": (column(seir_fit, "I"), column(seir_fit, "R")),
        "Persistence baseline": (persistence_forecast(obs_I), persistence_forecast(obs_R)),
    }
    results: Dict[str, Dict[str, Dict[str, float]]] = {}
    for name, (pred_I, pred_R) in candidates.items():
        results[name] = {
            "I": compute_error_metrics(obs_I, pred_I),
            "R": compute_error_metrics(obs_R, pred_R),
        }
        logger.info("%s: MSE(I)=%.3e MAE(I)=%.3e", name, results[name]["I"]["MSE"],
                    results[name]["I"]["MAE"])
    return results


def _seir_outputs(config: Mapping[str, Any]) -> Dict[str, float]:
    """Run an SEIR simulation and extract summary outputs."""
    model = SEIRModel(dict(config))
    result = model.run_simulation()
    infected = result["I"]
    peak_index = int(np.argmax(infected))
    return {
        "peak_I": float(infected[peak_index]),
        "peak_day": float(result["time"][peak_index]),
        "final_size": float(result["R"][-1] / model.N),
        "R0_basic": float(result["R0_basic"]),
    }


def run_sensitivity_analysis(
    base_config: Mapping[str, Any], relative_change: float = 0.2
) -> pd.DataFrame:
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter in SEIR_SENSITIVE_PARAMETERS is decreased and increased by
    ``relative_change``. Invalid cases are skipped with a warning.

    Returns:
        DataFrame with columns parameter, case (low/base/high), factor, value,
        peak_I, peak_day, final_size, R0_basic.
    """
    if not 0.0 < relative_change < 1.0:
        raise ValueError("relative_change must be in (0, 1)")
    rows = []
    base_output = _seir_outputs(base_config)
    rows.append({"parameter": "none", "case": "base", "factor": 1.0,
                 "value": float("nan"), **base_output})
    for param in SEIR_SENSITIVE_PARAMETERS:
        base_value = float(base_config[param])
        for case, factor in (("low", 1.0 - relative_change), ("base", 1.0),
                             ("high", 1.0 + relative_change)):
            cfg = dict(base_config)
            cfg[param] = base_value * factor
            if case == "base":
                output = base_output
            else:
                try:
                    output = _seir_outputs(cfg)
                except ValueError as exc:
                    logger.warning("Sensitivity case %s %s skipped: %s", param, case, exc)
                    continue
            rows.append({"parameter": param, "case": case, "factor": factor,
                         "value": cfg[param], **output})
    logger.info("Sensitivity analysis finished with %d rows", len(rows))
    return pd.DataFrame(rows)


def summarize_sensitivity(df: pd.DataFrame, relative_change: float) -> Dict[str, Dict[str, float]]:
    """Normalised sensitivity indices S = (dY / Y0) / (dp / p0) for each parameter.

    Central difference: dp/p0 = 2 * relative_change.
    """
    summary: Dict[str, Dict[str, float]] = {}
    metrics = ("peak_I", "final_size", "R0_basic")
    for param in SEIR_SENSITIVE_PARAMETERS:
        group = df[df["parameter"] == param]
        base = df[(df["parameter"] == "none") & (df["case"] == "base")]
        if group.empty or base.empty:
            continue
        low = group[group["case"] == "low"].iloc[0]
        high = group[group["case"] == "high"].iloc[0]
        base_row = base.iloc[0]
        indices: Dict[str, float] = {}
        for metric in metrics:
            y0 = float(base_row[metric])
            if y0 == 0.0:
                indices[f"S_{metric}"] = float("nan")
            else:
                indices[f"S_{metric}"] = float(
                    ((high[metric] - low[metric]) / y0) / (2.0 * relative_change)
                )
        summary[param] = indices
    return summary


def compare_latent_infectiousness(
    base_config: Mapping[str, Any],
    with_value: float = 1.0,
    without_value: float = 0.0,
) -> Dict[str, Dict[str, float]]:
    """Compare SEIR outcomes with and without infectiousness during incubation.

    Returns:
        {"without": metrics, "with": metrics, "difference": metrics_difference}
    """
    outcomes: Dict[str, Dict[str, float]] = {}
    for label, value in (("without", without_value), ("with", with_value)):
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = float(value)
        model = SEIRModel(cfg)
        result = model.run_simulation()
        infected = result["I"]
        peak_index = int(np.argmax(infected))
        outcomes[label] = {
            "latent_infectiousness": float(value),
            "peak_I": float(infected[peak_index]),
            "peak_day": float(result["time"][peak_index]),
            "final_size": float((model.N - result["S"][-1]) / model.N),
            "total_infected": float(model.N - result["S"][-1]),
            "max_E": float(np.max(result["E"])),
            "R0_basic": float(result["R0_basic"]),
        }
    keys = ("peak_I", "peak_day", "final_size", "total_infected", "max_E")
    outcomes["difference"] = {
        key: outcomes["with"][key] - outcomes["without"][key] for key in keys
    }
    return outcomes


def relative_reduction(baseline: float, value: float) -> Optional[float]:
    """Relative reduction of ``value`` compared with ``baseline`` (None if undefined)."""
    if baseline == 0:
        return None
    return 1.0 - value / baseline
