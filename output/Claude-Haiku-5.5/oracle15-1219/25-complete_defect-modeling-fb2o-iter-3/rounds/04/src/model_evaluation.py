"""Model prediction accuracy, parameter sensitivity and latent-period studies."""

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

from config import DEFAULT_PARAMETERS, write_text_lines
from models.base import require_number
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.seir_model import SEIRModel

LOGGER = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma")


@dataclass
class PredictionMetrics:
    """Mean squared error and mean absolute error of a prediction."""

    mse: float
    mae: float


def compute_metrics(observed, predicted):
    """Return MSE and MAE between two equally long series."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    if obs.size != pred.size:
        raise ValueError("observed and predicted series must have the same length")
    if obs.size == 0:
        raise ValueError("empty series")
    diff = obs - pred
    return PredictionMetrics(mse=float(np.mean(diff ** 2)),
                             mae=float(np.mean(np.abs(diff))))


def seir_base_config(params):
    """Complete a (possibly partial) SEIR parameter dictionary."""
    base = {**DEFAULT_PARAMETERS["seir"], **params}
    if "S0" not in params:
        base["S0"] = (float(base["N"]) - float(base["E0"])
                      - float(base["I0"]) - float(base["R0"]))
    return base


def _seir_indicators(base, overrides):
    """Run SEIR with overrides and return summary indicators."""
    cfg = dict(base)
    cfg.update(overrides)
    result = SEIRModel(cfg).run_simulation()
    infected = result["I"]
    peak_idx = int(np.argmax(infected))
    total_infected = result["E"][-1] + result["I"][-1] + result["R"][-1]
    return {
        "peak_infected": float(infected[peak_idx]),
        "peak_day": float(result["time"][peak_idx]),
        "peak_exposed": float(np.max(result["E"])),
        "final_recovered": float(result["R"][-1]),
        "final_total_infected": float(total_infected),
        "R0_basic": float(result["R0_basic"]),
    }


def _safe_div(numerator, denominator):
    """Division returning NaN for a zero denominator."""
    if denominator == 0:
        return float("nan")
    return numerator / denominator


def evaluate_models(observed, fitted, population, output_path):
    """Compare SI, SIR and SEIR predictions with observed data.

    Parameters
    ----------
    observed : dict
        Keys ``C`` (cumulative confirmed), ``I`` (active), ``E``, ``R``.
    fitted : dict
        Mapping ``"SI"``, ``"SIR"``, ``"SEIR"`` -> fitted parameter dict.
    population : float
        Total population.
    output_path : str or Path
        File receiving the comparison table.

    Returns
    -------
    list[str]
        Summary lines (also written to ``output_path``).
    """
    pop = require_number("population", population, positive=True)
    c_obs = np.asarray(observed["C"], dtype=float)
    i_obs = np.asarray(observed["I"], dtype=float)
    r_obs = np.asarray(observed["R"], dtype=float)
    e_obs = np.asarray(observed["E"], dtype=float)
    days = c_obs.size - 1
    c0 = max(c_obs[0], 1.0)
    i0 = max(i_obs[0], 1.0)
    r0 = max(r_obs[0], 0.0)
    e0 = max(e_obs[0], 0.0)

    si_pred = SIModel({
        "N": pop, "beta": fitted["SI"]["beta"], "r": 1.0,
        "S0": pop - c0, "I0": c0, "days": days, "dt": 1.0,
    }).run_simulation()
    sir_pred = SIRModel({
        "N": pop, "beta": fitted["SIR"]["beta"], "gamma": fitted["SIR"]["gamma"],
        "S0": pop - i0 - r0, "I0": i0, "R0": r0, "days": days, "dt": 1.0,
    }).run_simulation()
    seir_pred = SEIRModel({
        "N": pop, "beta": fitted["SEIR"]["beta"], "sigma": fitted["SEIR"]["sigma"],
        "gamma": fitted["SEIR"]["gamma"], "S0": pop - e0 - i0 - r0,
        "E0": e0, "I0": i0, "R0": r0, "days": days, "dt": 1.0,
    }).run_simulation()

    predictions = {
        "SI": {"cumulative": si_pred["I"]},
        "SIR": {"cumulative": sir_pred["I"] + sir_pred["R"],
                "active": sir_pred["I"], "removed": sir_pred["R"]},
        "SEIR": {"cumulative": seir_pred["E"] + seir_pred["I"] + seir_pred["R"],
                 "active": seir_pred["I"], "removed": seir_pred["R"]},
    }
    observed_map = {"cumulative": c_obs, "active": i_obs, "removed": r_obs}

    lines = ["Model comparison (prediction accuracy)", "=" * 40,
             f"{'model':<8}{'quantity':<14}{'MSE':>18}{'MAE':>18}"]
    best = None
    for model_name, quantities in predictions.items():
        for quantity, prediction in quantities.items():
            metrics = compute_metrics(observed_map[quantity], prediction)
            lines.append(f"{model_name:<8}{quantity:<14}{metrics.mse:>18.6g}{metrics.mae:>18.6g}")
            if quantity == "cumulative":
                if best is None or metrics.mse < best[1]:
                    best = (model_name, metrics.mse)
    if best is not None:
        lines.append("")
        lines.append(f"Best model on cumulative infections (lowest MSE): {best[0]}")
    write_text_lines(output_path, lines)
    return lines


def sensitivity_analysis(base_params, perturbation_percent, output_csv, summary_path):
    """One-at-a-time sensitivity of SEIR outputs to beta, sigma and gamma.

    Each parameter is perturbed by +/- ``perturbation_percent``. The
    normalized sensitivity index S = (dY / Y0) / (dp / p0) is computed with a
    central difference for the peak infections and the final recovered count.

    Returns
    -------
    list[str]
        Summary lines (also written to ``summary_path``).
    """
    perc = require_number("perturbation_percent", perturbation_percent, positive=True)
    frac = perc / 100.0
    base = seir_base_config(base_params)
    baseline = _seir_indicators(base, {})
    rows = []
    indices = {}
    for name in SENSITIVITY_PARAMETERS:
        base_value = float(base[name])
        pair = []
        for sign, factor in (("-", 1.0 - frac), ("+", 1.0 + frac)):
            value = base_value * factor
            ind = _seir_indicators(base, {name: value})
            pair.append(ind)
            rows.append({
                "parameter": name,
                "baseline_value": base_value,
                "perturbation": f"{sign}{perc:g}%",
                "perturbed_value": value,
                **ind,
            })
        s_peak = _safe_div(
            (pair[1]["peak_infected"] - pair[0]["peak_infected"]) / 1.0,
            baseline["peak_infected"]) / (2.0 * frac)
        s_final = _safe_div(
            (pair[1]["final_recovered"] - pair[0]["final_recovered"]) / 1.0,
            baseline["final_recovered"]) / (2.0 * frac)
        indices[name] = (s_peak, s_final)

    for row in rows:
        s_peak, s_final = indices[row["parameter"]]
        row["normalized_sensitivity_peak"] = s_peak
        row["normalized_sensitivity_final"] = s_final
    frame = pd.DataFrame(rows)
    output_csv = str(output_csv)
    frame.to_csv(output_csv, index=False)
    LOGGER.info("sensitivity table written to %s", output_csv)

    ranking = sorted(indices.items(), key=lambda kv: -abs(kv[1][0]) if np.isfinite(kv[1][0]) else 0.0)
    lines = ["Sensitivity analysis summary", "=" * 40,
             f"Perturbation: +/-{perc:g}%",
             f"Baseline peak infectious: {baseline['peak_infected']:.4f} "
             f"at day {baseline['peak_day']:.0f}",
             f"Baseline final recovered: {baseline['final_recovered']:.4f}",
             f"Baseline R0 (beta/gamma): {baseline['R0_basic']:.4f}",
             "", "Normalized sensitivity indices (peak infectious, final recovered):"]
    for name, (s_peak, s_final) in ranking:
        lines.append(f"  {name:<8} S_peak = {s_peak: .4f}   S_final = {s_final: .4f}")
    lines.append("")
    lines.append("Most influential parameter on peak infections: "
                 f"{ranking[0][0]}" if ranking else "No parameters analysed")
    write_text_lines(summary_path, lines)
    return lines


def latent_period_comparison(base_params, output_path):
    """Compare SEIR outputs with and without infectiousness in the latent period.

    Returns
    -------
    list[str]
        Summary lines (also written to ``output_path``).
    """
    base = seir_base_config(base_params)
    scenarios = [("without latent infectiousness", 0.0),
                 ("with latent infectiousness", 1.0)]
    results = {label: _seir_indicators(base, {"latent_infectiousness": factor})
               for label, factor in scenarios}
    lines = ["Latent period infectiousness comparison", "=" * 40]
    for label, _factor in scenarios:
        ind = results[label]
        lines.extend([
            f"Scenario: {label}",
            f"  peak infectious: {ind['peak_infected']:.4f} at day {ind['peak_day']:.0f}",
            f"  peak exposed: {ind['peak_exposed']:.4f}",
            f"  final recovered: {ind['final_recovered']:.4f}",
            f"  final total infected: {ind['final_total_infected']:.4f}",
            "",
        ])
    without = results[scenarios[0][0]]
    with_latent = results[scenarios[1][0]]
    lines.append("Difference (with minus without):")
    lines.append(f"  peak infectious: {with_latent['peak_infected'] - without['peak_infected']:.4f}")
    lines.append(f"  final total infected: "
                 f"{with_latent['final_total_infected'] - without['final_total_infected']:.4f}")
    lines.append("Conclusion: " + (
        "latent-period infectiousness increases the peak and the final epidemic size."
        if with_latent["peak_infected"] > without["peak_infected"]
        else "latent-period infectiousness does not increase the peak under these parameters."))
    write_text_lines(output_path, lines)
    return lines
