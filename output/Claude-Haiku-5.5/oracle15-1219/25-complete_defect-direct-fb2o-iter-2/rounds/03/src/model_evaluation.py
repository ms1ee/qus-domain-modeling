"""Model prediction error, parameter sensitivity and latent-period comparison."""

import logging
import math
from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from numerics import peak_value_and_day

logger = logging.getLogger(__name__)


def mse(observed, predicted):
    """Mean squared error between two equally long sequences."""
    observed = np.asarray(observed, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    if observed.shape != predicted.shape:
        raise ValueError("observed and predicted arrays must have the same shape")
    return float(np.mean((observed - predicted) ** 2))


def mae(observed, predicted):
    """Mean absolute error between two equally long sequences."""
    observed = np.asarray(observed, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    if observed.shape != predicted.shape:
        raise ValueError("observed and predicted arrays must have the same shape")
    return float(np.mean(np.abs(observed - predicted)))


def compare_predictions(observed, predictions):
    """Compute MSE and MAE of every model for every variable they share.

    Args:
        observed: dict variable -> observed array.
        predictions: dict model name -> dict variable -> predicted array.

    Returns:
        list[dict]: rows with keys model, variable, MSE, MAE.
    """
    rows = []
    for model_name, series in predictions.items():
        for variable, prediction in series.items():
            if variable not in observed:
                continue
            obs = np.asarray(observed[variable], dtype=float)
            pred = np.asarray(prediction, dtype=float)
            length = min(len(obs), len(pred))
            rows.append({
                "model": model_name,
                "variable": variable,
                "MSE": mse(obs[:length], pred[:length]),
                "MAE": mae(obs[:length], pred[:length]),
            })
    return rows


def write_model_comparison(rows, path):
    """Write the prediction accuracy table and a short conclusion to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["MODEL PREDICTION COMPARISON", "=" * 40,
             f"{'model':<10}{'variable':<10}{'MSE':>22}{'MAE':>22}"]
    for row in rows:
        lines.append(f"{row['model']:<10}{row['variable']:<10}"
                     f"{row['MSE']:>22.6g}{row['MAE']:>22.6g}")

    infected_rows = [r for r in rows if r["variable"] == "I"]
    if infected_rows:
        best = min(infected_rows, key=lambda r: r["MSE"])
        lines += ["", f"Conclusion: on the infectious-count series '{best['model']}' has the "
                      f"lowest MSE ({best['MSE']:.6g})."]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("Wrote model comparison to %s", path)


def sensitivity_analysis(base_config, factors=(0.8, 0.9, 1.0, 1.1, 1.2),
                         parameters=("beta", "sigma", "gamma")):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is multiplied by every factor while the others stay at base values.

    Returns:
        list[dict]: rows with parameter, factor, value, peak_I, peak_day,
        final_size (R at the end), total_infected.
    """
    rows = []
    for name in parameters:
        if name not in base_config:
            raise ValueError(f"parameter '{name}' missing from base configuration")
        base_value = float(base_config[name])
        for factor in factors:
            cfg = dict(base_config)
            cfg[name] = base_value * float(factor)
            result = SEIRModel(cfg).run_simulation()
            peak, day = peak_value_and_day(result["I"])
            rows.append({
                "parameter": name,
                "factor": float(factor),
                "value": base_value * float(factor),
                "peak_I": peak,
                "peak_day": day,
                "final_size": float(result["R"][-1]),
                "total_infected": float(cfg["N"] - result["S"][-1]),
            })
    return rows


def write_sensitivity_csv(rows, path):
    """Write the sensitivity rows to a CSV file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(rows, columns=["parameter", "factor", "value", "peak_I",
                                        "peak_day", "final_size", "total_infected"])
    frame.to_csv(path, index=False, float_format="%.6g")
    logger.info("Wrote sensitivity data to %s", path)


def write_sensitivity_summary(rows, path):
    """Write elasticities (relative output change per relative input change).

    Elasticity is computed from the lowest and highest factor of each parameter
    against the factor-1.0 baseline and the results are sorted by magnitude.

    Returns:
        list[tuple[str, float, float]]: (parameter, peak elasticity, final-size elasticity)
        sorted by absolute peak elasticity, largest first.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    summary = []
    for name in dict.fromkeys(row["parameter"] for row in rows):
        sub = sorted([r for r in rows if r["parameter"] == name], key=lambda r: r["factor"])
        base = [r for r in sub if math.isclose(r["factor"], 1.0)]
        if not base or len(sub) < 2:
            continue
        base = base[0]
        lo, hi = sub[0], sub[-1]
        span = hi["factor"] - lo["factor"]
        peak_el = _elasticity(lo["peak_I"], hi["peak_I"], base["peak_I"], span)
        final_el = _elasticity(lo["final_size"], hi["final_size"], base["final_size"], span)
        summary.append((name, peak_el, final_el))
    summary.sort(key=lambda item: abs(item[1]), reverse=True)

    lines = ["SENSITIVITY ANALYSIS SUMMARY (SEIR model)", "=" * 40,
             "Elasticity = relative change of output per relative change of parameter.",
             f"{'parameter':<12}{'peak_I elasticity':>22}{'final size elasticity':>24}"]
    for name, peak_el, final_el in summary:
        lines.append(f"{name:<12}{peak_el:>22.4f}{final_el:>24.4f}")
    if summary:
        lines += ["", f"Most influential parameter on peak infections: {summary[0][0]}"]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("Wrote sensitivity summary to %s", path)
    return summary


def _elasticity(low_value, high_value, base_value, span):
    """Relative change of output divided by relative change of input (finite difference)."""
    if base_value == 0 or span == 0:
        return float("nan")
    return ((high_value - low_value) / base_value) / span


def latent_period_comparison(base_config, epsilon=0.5):
    """Compare SEIR outcomes without (0) and with infectiousness during incubation.

    Args:
        base_config: SEIR configuration dict.
        epsilon: relative infectiousness of exposed individuals in the comparison case.

    Returns:
        list[dict]: rows with epsilon, peak_I, peak_day, final_size, total_infected.
    """
    if not 0.0 <= epsilon <= 1.0:
        raise ValueError("epsilon must lie in [0, 1]")
    rows = []
    for value in (0.0, float(epsilon)):
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = value
        result = SEIRModel(cfg).run_simulation()
        peak, day = peak_value_and_day(result["I"])
        rows.append({
            "epsilon": value,
            "peak_I": peak,
            "peak_day": day,
            "final_size": float(result["R"][-1]),
            "total_infected": float(cfg["N"] - result["S"][-1]),
        })
    return rows


def write_latent_comparison(rows, path):
    """Write the latent-period comparison and the relative differences to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    base, other = rows[0], rows[-1]
    lines = ["LATENT PERIOD INFECTIOUSNESS COMPARISON", "=" * 40,
             f"{'epsilon':>10}{'peak_I':>14}{'peak_day':>10}{'final_size':>14}"
             f"{'total_infected':>18}"]
    for row in rows:
        lines.append(f"{row['epsilon']:>10.3f}{row['peak_I']:>14.2f}{row['peak_day']:>10d}"
                     f"{row['final_size']:>14.2f}{row['total_infected']:>18.2f}")
    if base["peak_I"] > 0:
        peak_change = (other["peak_I"] - base["peak_I"]) / base["peak_I"] * 100.0
        lines.append("")
        lines.append(f"Peak infections change when exposed individuals transmit: "
                     f"{peak_change:+.2f}%")
    if base["total_infected"] > 0:
        size_change = (other["total_infected"] - base["total_infected"]) \
            / base["total_infected"] * 100.0
        lines.append(f"Total infections change: {size_change:+.2f}%")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("Wrote latent period comparison to %s", path)
