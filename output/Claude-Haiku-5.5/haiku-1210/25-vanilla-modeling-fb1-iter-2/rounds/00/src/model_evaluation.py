"""Sensitivity analysis, prediction-error comparison and latent-period comparison."""
import csv
import logging
import math

import numpy as np

from models.si_model import SIModel, DEFAULT_CONFIG as SI_DEFAULTS
from models.sir_model import SIRModel
from models.seir_model import SEIRModel, DEFAULT_CONFIG as SEIR_DEFAULTS
from parameter_estimation import compute_mse_mae
from report import write_lines

logger = logging.getLogger(__name__)

SENSITIVITY_VARIATIONS = (-0.2, -0.1, 0.1, 0.2)
ELASTICITY_STEP = 0.1

SENSITIVITY_SPECS = {
    "SI": {
        "cls": SIModel,
        "base": {"N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1, "days": 200, "dt": 0.1},
        "params": ["beta", "r"],
    },
    "SIR": {
        "cls": SIRModel,
        "base": {"N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9900, "I0": 100, "R0": 0,
                 "days": 100, "dt": 0.1},
        "params": ["beta", "gamma"],
    },
    "SEIR": {
        "cls": SEIRModel,
        "base": {"N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20.0,
                 "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1},
        "params": ["beta", "sigma", "gamma", "r"],
    },
}


def epidemic_metrics(result, population):
    """Peak infected count, peak day and final epidemic size (cumulative infections)."""
    infected = np.asarray(result["I"], dtype=float)
    time = np.asarray(result["time"], dtype=float)
    idx = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[idx]),
        "peak_day": float(time[idx]),
        "final_size": float(population - result["S"][-1]),
    }


def _elasticity(key, base_metrics, base_value, metrics_minus, metrics_plus):
    """Central-difference elasticity of an output with respect to a parameter."""
    if metrics_minus is None or metrics_plus is None:
        return float("nan")
    base_out = base_metrics[key]
    if base_out == 0 or base_value == 0:
        return float("nan")
    d_out = (metrics_plus[key] - metrics_minus[key]) / base_out
    d_param = (2 * ELASTICITY_STEP)  # relative change between -10% and +10%
    return d_out / d_param


def run_sensitivity_analysis(csv_path, summary_path, variations=SENSITIVITY_VARIATIONS):
    """Vary each parameter by the given relative amounts and record outputs.

    Writes a CSV table and a summary of elasticities. Returns a dictionary keyed by
    "MODEL.parameter" with elasticities of peak infected and final size.
    """
    rows = []
    elasticities = {}
    for model_name, spec in SENSITIVITY_SPECS.items():
        base_cfg = dict(spec["base"])
        population = base_cfg["N"]
        base_result = spec["cls"](base_cfg).run_simulation()
        base_metrics = epidemic_metrics(base_result, population)
        rows.append({
            "model": model_name, "parameter": "baseline", "variation_percent": 0.0,
            "parameter_value": "", **base_metrics,
        })
        for param in spec["params"]:
            base_value = float(base_cfg[param])
            per_variation = {}
            for variation in variations:
                cfg = dict(base_cfg)
                cfg[param] = base_value * (1.0 + variation)
                try:
                    result = spec["cls"](cfg).run_simulation()
                except ValueError as exc:
                    logger.warning("sensitivity case skipped (%s %s %+.0f%%): %s",
                                   model_name, param, variation * 100, exc)
                    continue
                metrics = epidemic_metrics(result, population)
                per_variation[variation] = metrics
                rows.append({
                    "model": model_name, "parameter": param,
                    "variation_percent": variation * 100.0,
                    "parameter_value": cfg[param], **metrics,
                })
            minus = per_variation.get(-ELASTICITY_STEP)
            plus = per_variation.get(ELASTICITY_STEP)
            elasticities[f"{model_name}.{param}"] = {
                "peak_infected": _elasticity("peak_infected", base_metrics, base_value, minus, plus),
                "final_size": _elasticity("final_size", base_metrics, base_value, minus, plus),
            }

    fieldnames = ["model", "parameter", "variation_percent", "parameter_value",
                  "peak_infected", "peak_day", "final_size"]
    with open(csv_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    ranked = sorted(
        elasticities.items(),
        key=lambda item: -abs(item[1]["peak_infected"]) if not math.isnan(item[1]["peak_infected"]) else 0.0,
    )
    lines = [
        "Sensitivity analysis summary",
        "Elasticity = relative change of output / relative change of parameter (central difference, +/-10%).",
        "Ranked by |elasticity of peak infected|:",
    ]
    for key, values in ranked:
        lines.append(
            f"  {key}: peak infected elasticity = {values['peak_infected']:.4f}, "
            f"final size elasticity = {values['final_size']:.4f}"
        )
    write_lines(summary_path, lines)
    logger.info("sensitivity analysis written to %s", csv_path)
    return elasticities


def run_latent_period_comparison(output_path):
    """Compare SEIR outcomes with and without infectiousness during the latent period."""
    base = dict(SEIR_DEFAULTS)
    without = SEIRModel({**base, "infectious_during_latent": False}).run_simulation()
    with_latent = SEIRModel({**base, "infectious_during_latent": True}).run_simulation()
    population = int(base["N"])
    m_without = epidemic_metrics(without, population)
    m_with = epidemic_metrics(with_latent, population)
    ratio = m_with["peak_infected"] / m_without["peak_infected"] if m_without["peak_infected"] else float("nan")
    if m_with["peak_infected"] > m_without["peak_infected"]:
        conclusion = "Infectiousness during the latent period raises the epidemic peak."
    else:
        conclusion = "Infectiousness during the latent period does not raise the epidemic peak."
    lines = [
        "Latent-period infectiousness comparison (SEIR, PRD parameters)",
        f"N={population}, beta={base['beta']}, sigma={base['sigma']}, gamma={base['gamma']}, "
        f"r={base['r']}, days={base['days']}",
        f"Without latent infectiousness: peak infected = {m_without['peak_infected']:.2f} "
        f"on day {m_without['peak_day']:.1f}; final size = {m_without['final_size']:.2f}",
        f"With latent infectiousness: peak infected = {m_with['peak_infected']:.2f} "
        f"on day {m_with['peak_day']:.1f}; final size = {m_with['final_size']:.2f}",
        f"Peak ratio (with / without) = {ratio:.4f}",
        conclusion,
    ]
    write_lines(output_path, lines)
    return {
        "peak_infected_with": m_with["peak_infected"],
        "peak_infected_without": m_without["peak_infected"],
        "output_file": str(output_path),
    }


def evaluate_model_predictions(observed, population, estimator, output_path, train_fraction=0.8):
    """Holdout comparison of SI, SIR and SEIR: fit on the first part of the data, predict the rest.

    Writes MSE and MAE for training and test windows. Returns a list of row dictionaries.
    """
    total = len(observed["I"])
    n_fit = max(2, int(round(total * train_fraction)))
    if n_fit >= total:
        n_fit = total - 1
    rows = []
    for name in ("SI", "SIR", "SEIR"):
        try:
            result = estimator.fit(name, observed, population, n_fit=n_fit)
        except ValueError as exc:
            logger.error("model %s skipped in evaluation: %s", name, exc)
            continue
        predicted = result.predicted["I"]
        train_mse, train_mae = compute_mse_mae(observed["I"][:n_fit], predicted[:n_fit])
        test_mse, test_mae = compute_mse_mae(observed["I"][n_fit:], predicted[n_fit:])
        rows.append({
            "model": name,
            "train_mse": train_mse, "train_mae": train_mae,
            "test_mse": test_mse, "test_mae": test_mae,
            "train_days": n_fit, "test_days": total - n_fit,
        })
    lines = [
        "Model prediction error comparison (infectious series I)",
        f"Training window: first {n_fit} days; test window: remaining {total - n_fit} days",
        "Model | train MSE | train MAE | test MSE | test MAE",
    ]
    for row in rows:
        lines.append(
            f"{row['model']} | {row['train_mse']:.2f} | {row['train_mae']:.2f} | "
            f"{row['test_mse']:.2f} | {row['test_mae']:.2f}"
        )
    if rows:
        best = min(rows, key=lambda r: r["test_mse"])
        lines.append("")
        lines.append(f"Conclusion: {best['model']} gives the lowest out-of-sample MSE "
                     f"({best['test_mse']:.2f}) among the compared models.")
    else:
        lines.append("No model could be evaluated.")
    write_lines(output_path, lines)
    return rows
