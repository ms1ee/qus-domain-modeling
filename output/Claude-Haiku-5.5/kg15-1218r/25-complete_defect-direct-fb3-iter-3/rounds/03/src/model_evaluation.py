"""Model evaluation: prediction accuracy, sensitivity analysis and latent-period comparison."""

import numpy as np
import pandas as pd

from models._checks import check_nonnegative, merge_config
from models.ode_utils import integrate_daily
from models.seir_model import SEIRModel

SENSITIVITY_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)


# ---------------------------------------------------------------- prediction accuracy
def compare_model_predictions(estimates):
    """Return one row per (model, variable) with MSE and MAE of the fitted predictions."""
    rows = []
    for name in ("SI", "SIR", "SEIR"):
        est = estimates[name]
        for variable in est["predicted"]:
            observed = est["observed"][variable]
            predicted = est["predicted"][variable]
            error = predicted - observed
            rows.append({
                "model": name,
                "variable": variable,
                "MSE": float(np.mean(error ** 2)),
                "MAE": float(np.mean(np.abs(error))),
            })
    return rows


def write_model_comparison(rows, path):
    """Write model_comparison.txt; returns the lines written (table and conclusions)."""
    table = pd.DataFrame(rows)
    lines = [
        "Model prediction accuracy against Hubei Province data",
        "",
        table.to_string(index=False, float_format=lambda v: f"{v:.6g}"),
        "",
        "Best model (lowest MSE) per variable:",
    ]
    for variable, group in table.groupby("variable", sort=False):
        best = group.loc[group["MSE"].idxmin()]
        lines.append(
            f"  {variable}: {best['model']} (MSE={best['MSE']:.6g}, MAE={best['MAE']:.6g})"
        )
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return lines


# ---------------------------------------------------------------- sensitivity
def _epidemic_metrics(result, population):
    """Peak, timing, attack rate and final recovered count of an SEIR-type run."""
    infected = np.asarray(result["I"], dtype=float)
    peak_index = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_index]),
        "peak_day": peak_index,
        "attack_rate": float((population - result["S"][-1]) / population),
        "final_recovered": float(result["R"][-1]),
    }


def run_sensitivity_analysis(base_config, parameters=("beta", "sigma", "gamma"),
                             factors=SENSITIVITY_FACTORS):
    """Vary each parameter by the given multiplicative factors and record SEIR outputs."""
    base_model = SEIRModel(base_config)
    base_cfg = dict(base_model.config)
    factors = sorted(set(float(f) for f in factors) | {1.0})
    rows = []
    for param in parameters:
        if param not in base_cfg:
            raise ValueError(f"unknown sensitivity parameter: {param}")
        for factor in factors:
            cfg = dict(base_cfg)
            cfg[param] = float(base_cfg[param]) * factor
            model = SEIRModel(cfg)
            result = model.run_simulation()
            metrics = _epidemic_metrics(result, model.N)
            rows.append({
                "parameter": param,
                "factor": factor,
                "value": cfg[param],
                **metrics,
                "R0": result["R0_basic"],
            })
    return pd.DataFrame(rows)


def compute_elasticities(table, metric):
    """Central-difference elasticity of ``metric`` with respect to each parameter (±10%)."""
    elasticities = {}
    for param, group in table.groupby("parameter", sort=False):
        base = group.loc[np.isclose(group["factor"], 1.0), metric]
        low = group.loc[np.isclose(group["factor"], 0.9), metric]
        high = group.loc[np.isclose(group["factor"], 1.1), metric]
        if base.empty or low.empty or high.empty:
            continue
        base_value = float(base.iloc[0])
        if abs(base_value) < 1e-12:
            elasticities[param] = float("nan")
        else:
            change = (float(high.iloc[0]) - float(low.iloc[0])) / base_value
            elasticities[param] = change / 0.2
    return elasticities


def write_sensitivity_outputs(table, csv_path, summary_path):
    """Write sensitivity_analysis.csv and its summary; returns the summary lines."""
    table.to_csv(csv_path, index=False)
    lines = ["Sensitivity analysis of the SEIR model", ""]
    lines.append("Elasticities (relative change of output per relative change of input, ±10%):")
    for metric in ("attack_rate", "peak_infected", "final_recovered"):
        values = compute_elasticities(table, metric)
        lines.append(f"  {metric}:")
        ranked = sorted(values.items(), key=lambda item: -abs(item[1]) if item[1] == item[1] else 0)
        for param, value in ranked:
            lines.append(f"    {param}: {value:.4f}")
    lines.append("")
    lines.append("Most influential parameter for attack rate: "
                 + _most_influential(compute_elasticities(table, "attack_rate")))
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return lines


def _most_influential(elasticities):
    """Name of the parameter with the largest finite absolute elasticity."""
    finite = {k: v for k, v in elasticities.items() if v == v}
    if not finite:
        return "undetermined"
    return max(finite, key=lambda k: abs(finite[k]))


# ---------------------------------------------------------------- latent period
def simulate_latent_infectiousness(config, latent_factor=0.5):
    """SEIR variant in which exposed individuals transmit with relative factor ``latent_factor``."""
    factor = check_nonnegative("latent_factor", latent_factor)
    model = SEIRModel(config)
    population, beta, sigma, gamma = model.N, model.beta, model.sigma, model.gamma

    def rhs(y):
        s, e, i, _ = y
        new_exposed = beta * s * (i + factor * e) / population
        return np.array([
            -new_exposed,
            new_exposed - sigma * e,
            sigma * e - gamma * i,
            gamma * i,
        ])

    traj = integrate_daily(rhs, [model.S0, model.E0, model.I0, model.R0],
                           model.days, model.dt)
    return {
        "time": np.arange(model.days + 1, dtype=float),
        "S": traj[:, 0].copy(),
        "E": traj[:, 1].copy(),
        "I": traj[:, 2].copy(),
        "R": traj[:, 3].copy(),
    }


def compare_latent_infectiousness(scenarios, latent_factor=0.5):
    """Compare SEIR with non-infectious and infectious incubation for each scenario.

    ``scenarios`` maps a label to an SEIR configuration dictionary.
    """
    rows = []
    for label, config in scenarios.items():
        model = SEIRModel(config)
        standard = model.run_simulation()
        latent = simulate_latent_infectiousness(model.config, latent_factor)
        variants = (
            ("non-infectious incubation", standard),
            (f"infectious incubation (factor {latent_factor:g})", latent),
        )
        for variant, result in variants:
            rows.append({
                "scenario": label,
                "variant": variant,
                "R0": float(model.basic_reproduction_number),
                **_epidemic_metrics(result, model.N),
            })
    return pd.DataFrame(rows)


def write_latent_comparison(table, path):
    """Write latent_period_comparison.txt; returns the lines written."""
    lines = ["Comparison of models with and without infectiousness in the incubation period",
             ""]
    lines.append(table.to_string(index=False, float_format=lambda v: f"{v:.6g}"))
    lines.append("")
    for label, group in table.groupby("scenario", sort=False):
        if len(group) < 2:
            continue
        base = group.iloc[0]
        other = group.iloc[1]
        if base["peak_infected"] > 0:
            change = (other["peak_infected"] - base["peak_infected"]) / base["peak_infected"]
        else:
            change = float("nan")
        lines.append(
            f"{label}: peak infections change by {change * 100:+.2f}% and attack rate "
            f"changes from {base['attack_rate']:.4f} to {other['attack_rate']:.4f} "
            f"when incubating individuals are infectious."
        )
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return lines


def merged_seir_config(base, overrides=None):
    """Return a complete SEIR configuration built from ``base`` and ``overrides``."""
    cfg = merge_config(base, overrides)
    return cfg
