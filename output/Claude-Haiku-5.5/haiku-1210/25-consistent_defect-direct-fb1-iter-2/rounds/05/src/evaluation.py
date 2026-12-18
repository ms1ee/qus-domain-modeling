"""Model evaluation: prediction errors, sensitivity analysis, latent-period and
isolation-strategy comparisons."""

import logging
import math

import numpy as np

from config import SEIR_CONFIG, SPATIAL_CONFIG
from models.base import merge_config
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from utils import format_table, write_csv, write_text

logger = logging.getLogger(__name__)

DEFAULT_ISOLATION_SCENARIOS = {
    "no_isolation": (0.0, 0.0),
    "exposed_isolation": (1.0 / 5.0, 0.0),
    "infectious_isolation": (0.0, 1.0 / 3.0),
    "combined_isolation": (1.0 / 5.0, 1.0 / 3.0),
}


# ------------------------------------------------------------ error metrics
def _align(observed, predicted):
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    n = min(obs.size, pred.size)
    if n == 0:
        raise ValueError("cannot compute error metrics on empty arrays")
    return obs[:n], pred[:n]


def mse(observed, predicted):
    """Mean squared error."""
    obs, pred = _align(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def mae(observed, predicted):
    """Mean absolute error."""
    obs, pred = _align(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


def compare_predictions(observed, predictions):
    """Compute MSE and MAE for every (model, variable) pair present in both inputs.

    ``observed`` maps variable -> array; ``predictions`` maps model -> {variable: array}.
    """
    rows = []
    for model_name, series in predictions.items():
        for variable, prediction in series.items():
            if variable not in observed:
                continue
            rows.append({
                "model": model_name,
                "variable": variable,
                "MSE": mse(observed[variable], prediction),
                "MAE": mae(observed[variable], prediction),
            })
    return rows


def best_models(rows):
    """Return {variable: model_name} with the lowest MSE for each variable."""
    best = {}
    for row in rows:
        current = best.get(row["variable"])
        if current is None or row["MSE"] < current["MSE"]:
            best[row["variable"]] = row
    return {variable: row["model"] for variable, row in best.items()}


def write_model_comparison(path, rows):
    """Write the prediction-accuracy table and the best-model conclusions."""
    lines = ["Model prediction comparison (observed vs. fitted trajectories)", ""]
    lines.append(format_table(rows, ["model", "variable", "MSE", "MAE"], float_fmt="{:.4f}"))
    lines.append("")
    lines.append("Best model by MSE:")
    for variable, model_name in best_models(rows).items():
        lines.append(f"  {variable}: {model_name}")
    return write_text(path, "\n".join(lines) + "\n")


# ------------------------------------------------------------ SEIR metrics
def seir_metrics(config):
    """Run an SEIR simulation and return summary metrics."""
    model = SEIRModel(config)
    result = model.run_simulation()
    infected = result["I"]
    peak_index = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_index]),
        "peak_day": float(result["time"][peak_index]),
        "final_recovered": float(result["R"][-1]),
        "total_infected": float(model.N - result["S"][-1]),
    }


def _elasticity(y_low, y_high, y_base, base_value, rel_change):
    """Central-difference elasticity (relative output change / relative input change)."""
    if y_base == 0 or base_value == 0:
        return float("nan")
    return ((y_high - y_low) / y_base) / (2.0 * rel_change)


def sensitivity_analysis(base_config=None, parameters=("beta", "r", "sigma", "gamma"),
                         rel_change=0.2):
    """Perturb each parameter by +/- rel_change and measure SEIR output changes.

    Returns (rows, summary): rows are CSV-ready dictionaries; summary is a list of
    (parameter, elasticity dict) tuples.
    """
    base = merge_config(SEIR_CONFIG, base_config)
    base_metrics = seir_metrics(base)
    rows, summary = [], []
    for name in parameters:
        if name not in base:
            raise KeyError(f"unknown sensitivity parameter '{name}'")
        base_value = float(base[name])
        low_cfg, high_cfg = dict(base), dict(base)
        low_cfg[name] = base_value * (1.0 - rel_change)
        high_cfg[name] = base_value * (1.0 + rel_change)
        m_low = seir_metrics(low_cfg)
        m_high = seir_metrics(high_cfg)
        elasticity = {
            "peak_infected": _elasticity(m_low["peak_infected"], m_high["peak_infected"],
                                         base_metrics["peak_infected"], base_value, rel_change),
            "total_infected": _elasticity(m_low["total_infected"], m_high["total_infected"],
                                          base_metrics["total_infected"], base_value, rel_change),
        }
        summary.append((name, elasticity))
        for scenario, value, metrics in (("base", base_value, base_metrics),
                                         ("low", low_cfg[name], m_low),
                                         ("high", high_cfg[name], m_high)):
            rows.append({
                "parameter": name,
                "scenario": scenario,
                "value": float(value),
                "peak_infected": metrics["peak_infected"],
                "peak_day": metrics["peak_day"],
                "final_recovered": metrics["final_recovered"],
                "total_infected": metrics["total_infected"],
                "elasticity_peak_infected": elasticity["peak_infected"],
                "elasticity_total_infected": elasticity["total_infected"],
            })
    return rows, summary


SENSITIVITY_HEADER = ["parameter", "scenario", "value", "peak_infected", "peak_day",
                      "final_recovered", "total_infected", "elasticity_peak_infected",
                      "elasticity_total_infected"]


def write_sensitivity_csv(path, rows):
    """Save sensitivity rows as CSV."""
    return write_csv(path, SENSITIVITY_HEADER, rows)


def write_sensitivity_summary(path, summary, rel_change):
    """Write a ranked summary of parameter influence on the final epidemic size."""
    ranked = sorted(summary, key=lambda item: -abs(item[1]["total_infected"])
                    if not math.isnan(item[1]["total_infected"]) else 0.0)
    lines = [f"Sensitivity analysis (+/- {rel_change * 100:.0f}% perturbation, SEIR model)",
             "Elasticity = relative change of output / relative change of parameter", ""]
    lines.append(f"{'parameter':<12}{'elast_total_infected':>24}{'elast_peak_infected':>24}")
    for name, elasticity in ranked:
        lines.append(f"{name:<12}{elasticity['total_infected']:>24.4f}"
                     f"{elasticity['peak_infected']:>24.4f}")
    lines.append("")
    if ranked:
        lines.append(f"Most influential parameter on total infections: {ranked[0][0]}")
    return write_text(path, "\n".join(lines) + "\n")


# ---------------------------------------------------------- latent period
def latent_period_comparison(base_config=None, infectivities=(0.0, 0.5, 1.0)):
    """Compare SEIR outcomes with different infectiousness during the incubation period.

    ``latent_infectivity`` 0 means exposed individuals do not transmit; 1 means they
    transmit as strongly as infectious individuals.
    """
    rows = []
    for eps in infectivities:
        cfg = merge_config(SEIR_CONFIG, base_config)
        cfg["latent_infectivity"] = float(eps)
        metrics = seir_metrics(cfg)
        metrics["latent_infectivity"] = float(eps)
        rows.append(metrics)
    return rows


def write_latent_comparison(path, rows):
    """Write the latent-period comparison table."""
    lines = ["Latent-period infectiousness comparison (SEIR model)",
             "latent_infectivity = 0: exposed individuals are not infectious;",
             "latent_infectivity = 1: exposed individuals transmit like infectious ones.", ""]
    columns = ["latent_infectivity", "peak_infected", "peak_day", "final_recovered",
               "total_infected"]
    lines.append(format_table(rows, columns, float_fmt="{:.4f}"))
    if len(rows) >= 2:
        base, other = rows[0], rows[-1]
        if base["total_infected"] > 0:
            ratio = other["total_infected"] / base["total_infected"]
            lines.append("")
            lines.append(f"Total infections ratio (latent_infectivity={other['latent_infectivity']:g} "
                         f"vs {base['latent_infectivity']:g}): {ratio:.4f}")
    return write_text(path, "\n".join(lines) + "\n")


# ------------------------------------------------------ isolation strategies
def compare_isolation_strategies(spatial_config=None, scenarios=None, replicates=2):
    """Run the spatial model under several isolation strategies and summarise them.

    Returns a list of dicts with mean and standard deviation of the attack rate
    (fraction ever infected) and of the peak infectious count.
    """
    scenarios = scenarios or DEFAULT_ISOLATION_SCENARIOS
    base_seed = int(merge_config(SPATIAL_CONFIG, spatial_config).get("seed") or 0)
    rows = []
    for name, (v1, v2) in scenarios.items():
        attack_rates, peaks = [], []
        for replicate in range(replicates):
            cfg = merge_config(SPATIAL_CONFIG, spatial_config)
            cfg.update({"v1": v1, "v2": v2, "seed": base_seed + replicate})
            model = SpatialBrownianModel(cfg)
            result = model.run_simulation()
            population = model.num_individuals
            attack_rates.append((population - result["S"][-1]) / population)
            peaks.append(float(result["I"].max()))
        rows.append({
            "scenario": name,
            "v1_exposed_rate": float(v1),
            "v2_infectious_rate": float(v2),
            "attack_rate_mean": float(np.mean(attack_rates)),
            "attack_rate_std": float(np.std(attack_rates)),
            "peak_infected_mean": float(np.mean(peaks)),
            "replicates": replicates,
        })
        logger.info("isolation scenario %s: attack rate %.4f", name, np.mean(attack_rates))
    return rows


def write_isolation_comparison(path, rows):
    """Write the isolation-strategy comparison table."""
    columns = ["scenario", "v1_exposed_rate", "v2_infectious_rate", "attack_rate_mean",
               "attack_rate_std", "peak_infected_mean", "replicates"]
    lines = ["Isolation strategy comparison (spatial Brownian SEIR model)", ""]
    lines.append(format_table(rows, columns, float_fmt="{:.4f}"))
    if rows:
        best = min(rows, key=lambda row: row["attack_rate_mean"])
        baseline = next((row for row in rows if row["scenario"] == "no_isolation"), None)
        lines.append("")
        lines.append(f"Most effective strategy (lowest attack rate): {best['scenario']}")
        if baseline and baseline["attack_rate_mean"] > 0:
            reduction = 1.0 - best["attack_rate_mean"] / baseline["attack_rate_mean"]
            lines.append(f"Reduction relative to no isolation: {reduction * 100:.1f}%")
    return write_text(path, "\n".join(lines) + "\n")
