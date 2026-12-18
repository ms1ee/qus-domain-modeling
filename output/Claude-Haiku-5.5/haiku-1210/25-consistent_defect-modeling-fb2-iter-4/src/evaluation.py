"""Model evaluation: prediction errors, sensitivity analysis, latent-period comparison
and result consistency checks."""
from __future__ import annotations

import numpy as np

from config import SEIR_CONFIG
from models.seir_model import SEIRModel

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


def compute_error_metrics(observed, predicted) -> dict:
    """Mean squared error and mean absolute error over the overlapping points."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(obs.size, pred.size)
    if n == 0:
        raise ValueError("no data points available for error computation")
    diff = pred[:n] - obs[:n]
    return {"mse": float(np.mean(diff ** 2)), "mae": float(np.mean(np.abs(diff))), "n_points": n}


def compare_models(observed_infectious, fits: dict) -> list:
    """Rank fitted models by MSE of predicted infectious cases against observations."""
    rows = []
    for name, fit in fits.items():
        if fit is None or "I" not in fit.fitted:
            continue
        rows.append({"model": name, **compute_error_metrics(observed_infectious, fit.fitted["I"])})
    rows.sort(key=lambda row: row["mse"])
    return rows


def _peak(series) -> tuple:
    index = int(np.argmax(series))
    return float(series[index]), index


def sensitivity_analysis(base_config=None, variation: float = 0.2,
                         parameters=SENSITIVITY_PARAMETERS) -> list:
    """One-at-a-time sensitivity of the SEIR peak and final size to +/- variation.

    The impact score is the absolute elasticity of the peak infectious count:
    (relative change of peak) / (relative change of parameter).
    """
    if not 0 < variation < 1:
        raise ValueError("variation must lie in (0, 1)")
    base = dict(SEIR_CONFIG if base_config is None else base_config)
    rows = []
    for name in parameters:
        if name not in base:
            raise KeyError(f"parameter {name!r} missing from base configuration")
        base_value = float(base[name])
        outputs = {}
        for label, factor in (("low", 1.0 - variation), ("base", 1.0), ("high", 1.0 + variation)):
            cfg = dict(base)
            cfg[name] = base_value * factor
            result = SEIRModel(cfg).run_simulation()
            peak, peak_day = _peak(result["I"])
            outputs[label] = {
                "value": base_value * factor,
                "peak_infectious": peak,
                "peak_day": peak_day,
                "final_size": float(result["R"][-1]),
            }
        base_peak = outputs["base"]["peak_infectious"]
        if base_peak > 0:
            elasticity = abs(
                (outputs["high"]["peak_infectious"] - outputs["low"]["peak_infectious"])
                / base_peak / (2.0 * variation)
            )
        else:
            elasticity = 0.0
        for label in ("low", "base", "high"):
            rows.append({"parameter": name, "scenario": label, **outputs[label],
                         "impact_score": elasticity})
    return rows


def summarize_sensitivity(rows: list) -> list:
    """One row per parameter, ranked by impact score (largest first)."""
    seen = {}
    for row in rows:
        seen.setdefault(row["parameter"], row["impact_score"])
    ranked = sorted(seen.items(), key=lambda item: item[1], reverse=True)
    return [{"rank": i + 1, "parameter": name, "impact_score": score}
            for i, (name, score) in enumerate(ranked)]


def latent_period_comparison(base_config=None, infectivities=(0.0, 0.5, 1.0)) -> list:
    """Compare SEIR outcomes when exposed individuals are not (0) or are (>0) infectious."""
    base = dict(SEIR_CONFIG if base_config is None else base_config)
    rows = []
    baseline_final = None
    for k in infectivities:
        cfg = dict(base)
        cfg["latent_infectivity"] = float(k)
        model = SEIRModel(cfg)
        result = model.run_simulation()
        peak, peak_day = _peak(result["I"])
        final = float(result["R"][-1])
        if baseline_final is None:
            baseline_final = final
        change = (final - baseline_final) / baseline_final * 100.0 if baseline_final else 0.0
        rows.append({
            "latent_infectivity": float(k),
            "peak_infectious": peak,
            "peak_day": peak_day,
            "final_size": final,
            "R0_basic": result["R0_basic"],
            "final_size_change_pct": change,
        })
    return rows


def check_result_consistency(result: dict, population: float, tol: float = 1e-3) -> list:
    """Return a list of consistency problems: missing data, NaN, negative values or
    compartment totals that deviate from the population by more than tol (relative)."""
    issues = []
    keys = [k for k in ("S", "E", "I", "R", "Sq", "Eq", "H") if k in result]
    if not keys:
        return ["no compartments found in result"]
    total = np.zeros_like(np.asarray(result[keys[0]], dtype=float))
    for key in keys:
        values = np.asarray(result[key], dtype=float)
        if not np.all(np.isfinite(values)):
            issues.append(f"{key} contains non-finite values")
        if np.any(values < -tol * population):
            issues.append(f"{key} contains negative values")
        total = total + values
    deviation = float(np.max(np.abs(total - population))) / float(population)
    if deviation > tol:
        issues.append(f"compartments deviate from N by a relative {deviation:.2e}")
    return issues
