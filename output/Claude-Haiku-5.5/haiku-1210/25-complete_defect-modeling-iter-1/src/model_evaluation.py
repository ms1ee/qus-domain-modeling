"""Sensitivity analysis, prediction error metrics, latent-period comparison and reporting."""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from models._integrators import integrate_daily
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from settings import (
    RESULTS_DIR,
    SEIR_CONFIG,
    SIR_CONFIG,
    check_compartments,
    check_nonnegative,
    check_positive,
    merge_config,
)

logger = logging.getLogger(__name__)

VARIATIONS = (-0.2, -0.1, 0.0, 0.1, 0.2)
SIR_SENSITIVE_PARAMETERS = ("beta", "gamma")
SEIR_SENSITIVE_PARAMETERS = ("beta", "sigma", "gamma")


def epidemic_metrics(infectious, susceptible, recovered, population):
    """Peak infectious count, peak day, final recovered and total infected."""
    infectious = np.asarray(infectious, dtype=float)
    susceptible = np.asarray(susceptible, dtype=float)
    recovered = np.asarray(recovered, dtype=float)
    peak_index = int(np.argmax(infectious))
    return {
        "peak_infected": float(infectious[peak_index]),
        "peak_day": peak_index,
        "final_recovered": float(recovered[-1]),
        "total_infected": float(population - susceptible[-1]),
    }


def _write_text(path, lines):
    """Write text lines to ``path``, creating directories as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except OSError as exc:
        raise OSError(f"cannot write {path}: {exc}") from exc
    return path


def run_sensitivity_analysis(sir_config=None, seir_config=None,
                             output_csv=None, summary_path=None):
    """Vary each sensitive parameter by -20%..+20% and record epidemic metrics.

    Returns
    -------
    (pandas.DataFrame, list[str]) : the result table and summary lines.
    The table is written to output_csv and the summary to summary_path when given.
    """
    output_csv = Path(output_csv) if output_csv else RESULTS_DIR / "sensitivity_analysis.csv"
    summary_path = Path(summary_path) if summary_path else RESULTS_DIR / "sensitivity_analysis_summary.txt"
    sir_base = merge_config(SIR_CONFIG, sir_config)
    seir_base = merge_config(SEIR_CONFIG, seir_config)

    rows = []
    specs = (
        ("SIR", sir_base, SIR_SENSITIVE_PARAMETERS, SIRModel),
        ("SEIR", seir_base, SEIR_SENSITIVE_PARAMETERS, SEIRModel),
    )
    for model_name, base, parameters, model_class in specs:
        for parameter in parameters:
            base_value = check_positive(parameter, base[parameter])
            for variation in VARIATIONS:
                cfg = dict(base)
                cfg[parameter] = base_value * (1.0 + variation)
                result = model_class(cfg).run_simulation()
                metrics = epidemic_metrics(result["I"], result["S"], result["R"], cfg["N"])
                rows.append(
                    {
                        "model": model_name,
                        "parameter": parameter,
                        "variation_percent": round(variation * 100.0, 6),
                        "parameter_value": cfg[parameter],
                        **metrics,
                    }
                )

    table = pd.DataFrame(rows)
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(output_csv, index=False, float_format="%.6g")
    lines = _sensitivity_summary_lines(table)
    _write_text(summary_path, ["Sensitivity analysis summary", ""] + lines)
    return table, lines


def _sensitivity_summary_lines(table):
    """Compute elasticities (relative output change per relative input change, +10%)."""
    lines = ["Elasticity = (relative change of output) / (relative change of parameter), +10% variation"]
    elasticities = []
    for (model, parameter), group in table.groupby(["model", "parameter"], sort=False):
        base = group[np.isclose(group["variation_percent"], 0.0)].iloc[0]
        up = group[np.isclose(group["variation_percent"], 10.0)].iloc[0]
        for output in ("peak_infected", "total_infected"):
            if base[output] > 0:
                elasticity = ((up[output] - base[output]) / base[output]) / 0.1
            else:
                elasticity = float("nan")
            elasticities.append((model, parameter, output, elasticity))
            lines.append(f"{model} {parameter} -> {output}: elasticity = {elasticity:.4f}")
    valid = [item for item in elasticities if np.isfinite(item[3])]
    if valid:
        most = max(valid, key=lambda item: abs(item[3]))
        lines.append(
            f"Most sensitive: {most[0]} parameter '{most[1]}' on {most[2]} "
            f"(elasticity {most[3]:.4f})"
        )
    return lines


def compute_errors(observed, predicted):
    """Return (MSE, MAE) between observed and predicted series over their common length."""
    observed = np.asarray(observed, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    n = min(observed.size, predicted.size)
    if n < 2:
        raise ValueError("at least two points are needed to compute errors")
    difference = observed[:n] - predicted[:n]
    if not np.all(np.isfinite(difference)):
        raise ValueError("non-finite values in error computation")
    return float(np.mean(difference ** 2)), float(np.mean(np.abs(difference)))


def compare_models(observed, predictions, output_path=None):
    """Compare model predictions with observations using MSE and MAE.

    observed    : dict variable -> array, e.g. {"I": ..., "R": ...}.
    predictions : dict model -> dict variable -> array.
    Returns dict model -> variable -> {"MSE": float, "MAE": float}.
    """
    results = {}
    for model_name, series_map in predictions.items():
        results[model_name] = {}
        for variable, prediction in series_map.items():
            if variable not in observed:
                continue
            mse, mae = compute_errors(observed[variable], prediction)
            results[model_name][variable] = {"MSE": mse, "MAE": mae}

    lines = [
        "Model prediction error comparison",
        "Metrics: MSE (mean squared error), MAE (mean absolute error)",
        "",
        f"{'model':<8}{'variable':<10}{'MSE':>18}{'MAE':>18}",
    ]
    for model_name, variables in results.items():
        for variable, metric in variables.items():
            lines.append(
                f"{model_name:<8}{variable:<10}{metric['MSE']:>18.4f}{metric['MAE']:>18.4f}"
            )
    lines.append("")
    best = best_model_for(results, "I")
    if best is not None:
        lines.append(f"Conclusion: {best} gives the most accurate infectious-count predictions (lowest MSE).")
    if output_path is not None:
        _write_text(output_path, lines)
    return results


def best_model_for(results, variable):
    """Return the model name with the lowest MSE for ``variable``, or None."""
    candidates = [
        (metrics[variable]["MSE"], model)
        for model, metrics in results.items()
        if variable in metrics
    ]
    if not candidates:
        return None
    return min(candidates)[1]


def simulate_with_latent_infectiousness(config, latent_factor):
    """Simulate SEIR where exposed people transmit with relative weight ``latent_factor``.

    latent_factor = 0 is the standard SEIR (no infectiousness during incubation);
    latent_factor = 1 means exposed people are as infectious as infectious people.
    """
    cfg = merge_config(SEIR_CONFIG, config)
    population = check_positive("N", cfg["N"])
    beta = check_nonnegative("beta", cfg["beta"])
    sigma = check_positive("sigma", cfg["sigma"])
    gamma = check_positive("gamma", cfg["gamma"])
    factor = check_nonnegative("latent_factor", latent_factor)
    days = int(cfg["days"])
    dt = float(cfg["dt"])
    initial = check_compartments(
        population,
        {"S0": cfg["S0"], "E0": cfg["E0"], "I0": cfg["I0"], "R0": cfg["R0"]},
    )

    def derivatives(y):
        s, e, i, r = y
        infection = beta * s * (i + factor * e) / population
        return np.array([-infection, infection - sigma * e, sigma * e - gamma * i, gamma * i])

    trajectory = integrate_daily(
        derivatives,
        [initial["S0"], initial["E0"], initial["I0"], initial["R0"]],
        days,
        dt,
    )
    return {
        "S": trajectory[:, 0],
        "E": trajectory[:, 1],
        "I": trajectory[:, 2],
        "R": trajectory[:, 3],
        "N": population,
    }


def compare_latent_infectiousness(base_config=None, factors=(0.0, 0.5, 1.0), output_path=None):
    """Compare epidemic outcomes for several incubation-period infectiousness levels.

    Returns a list of dicts, one per factor, with the epidemic metrics and the
    difference in total infected relative to the factor-0 (standard SEIR) scenario.
    """
    rows = []
    for factor in factors:
        result = simulate_with_latent_infectiousness(base_config, factor)
        metrics = epidemic_metrics(result["I"], result["S"], result["R"], result["N"])
        rows.append({"latent_factor": float(factor), **metrics})
    baseline = next((row for row in rows if row["latent_factor"] == 0.0), rows[0])
    for row in rows:
        row["total_infected_difference_vs_standard"] = row["total_infected"] - baseline["total_infected"]

    if output_path is not None:
        lines = [
            "Latent-period infectiousness comparison",
            "latent_factor = 0: exposed individuals are not infectious (standard SEIR)",
            "latent_factor = 1: exposed individuals are as infectious as infectious individuals",
            "",
            f"{'factor':>8}{'peak_infected':>16}{'peak_day':>10}{'final_recovered':>18}"
            f"{'total_infected':>17}{'diff_vs_standard':>19}",
        ]
        for row in rows:
            lines.append(
                f"{row['latent_factor']:>8.2f}{row['peak_infected']:>16.1f}{row['peak_day']:>10d}"
                f"{row['final_recovered']:>18.1f}{row['total_infected']:>17.1f}"
                f"{row['total_infected_difference_vs_standard']:>19.1f}"
            )
        _write_text(output_path, lines)
    return rows


def write_seir_summary(path, result):
    """Write a short summary of a SEIR simulation result to a text file."""
    infectious = np.asarray(result["I"])
    peak_day = int(np.argmax(infectious))
    lines = [
        "SEIR model summary",
        f"Basic reproduction number R0 = beta/gamma: {result['R0_basic']:.4f}",
        f"Simulated days: {len(result['time']) - 1}",
        f"Peak infectious: {infectious[peak_day]:.2f} on day {peak_day}",
        f"Final susceptible S: {result['S'][-1]:.2f}",
        f"Final exposed E: {result['E'][-1]:.2f}",
        f"Final infectious I: {result['I'][-1]:.2f}",
        f"Final recovered R: {result['R'][-1]:.2f}",
    ]
    return _write_text(path, lines)


def write_analysis_summary(path, sections):
    """Write the analysis report.

    sections : list of (title, lines) tuples.
    """
    lines = ["Analysis summary: Markov-chain infectious disease models with Brownian motion", ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no results)"])
        lines.append("")
    return _write_text(path, lines)
