"""Model evaluation: prediction accuracy, sensitivity, latent-period infectiousness,
isolation strategies, consistency checks and the analysis report."""

import logging
import math

import numpy as np
import pandas as pd

from config import write_lines
from models._common import integrate_ode, merge_config
from models.seir_model import SEIRModel
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import ParameterEstimator

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
SENSITIVITY_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)
COMPARTMENT_KEYS = ("S", "E", "I", "Sq", "Eq", "H", "R")


def mean_squared_error(observed, predicted):
    """Mean squared error between two arrays."""
    observed = np.asarray(observed, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    return float(np.mean((observed - predicted) ** 2))


def mean_absolute_error(observed, predicted):
    """Mean absolute error between two arrays."""
    observed = np.asarray(observed, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    return float(np.mean(np.abs(observed - predicted)))


def population_deviation(result, population):
    """Maximum relative deviation of the compartment sum from the population (consistency check)."""
    keys = [k for k in COMPARTMENT_KEYS if k in result]
    total = np.sum([np.asarray(result[k], dtype=float) for k in keys], axis=0)
    return float(np.max(np.abs(total - population)) / population)


def evaluate_models(processed, population, fits, path, holdout_fraction=0.7):
    """Compare SI, SIR and SEIR on the observed active infections.

    In-sample errors use the fits on all days. Hold-out errors refit the models on the
    first ``holdout_fraction`` of the days and forecast the remaining days from day 0.
    """
    estimator = ParameterEstimator(processed, population)
    n = len(processed)
    cut = int(round(n * holdout_fraction))
    cut = min(max(cut, 5), n - 1)
    train = ParameterEstimator(processed.iloc[:cut].reset_index(drop=True), population)
    holdout_fits = train.fit_all()

    observed = processed["I"].to_numpy(float)
    rows = []
    for name in ("SI", "SIR", "SEIR"):
        if name not in fits or name not in holdout_fits:
            continue
        in_sample = fits[name]["fitted"]["I"]
        forecast = estimator.predict(name, holdout_fits[name]["parameter_values"])["I"]
        rows.append({
            "model": name,
            "in_sample_mse": mean_squared_error(observed, in_sample),
            "in_sample_mae": mean_absolute_error(observed, in_sample),
            "holdout_mse": mean_squared_error(observed[cut:], forecast[cut:]),
            "holdout_mae": mean_absolute_error(observed[cut:], forecast[cut:]),
            "parameters": ", ".join("%s=%.5g" % (k, v) for k, v in
                                    zip(fits[name]["parameter_names"],
                                        fits[name]["parameter_values"])),
        })

    best = min(rows, key=lambda r: r["holdout_mae"]) if rows else None
    lines = [
        "Model comparison: prediction accuracy on observed daily active infections (I)",
        "In-sample: fitted on all %d days. Hold-out: fitted on the first %d days, forecast "
        "the remaining %d days from day 0." % (n, cut, n - cut),
        "",
        "%-6s %14s %14s %14s %14s  %s" % ("Model", "MSE(in)", "MAE(in)",
                                          "MSE(holdout)", "MAE(holdout)", "parameters"),
    ]
    for row in rows:
        lines.append("%-6s %14.2f %14.2f %14.2f %14.2f  %s"
                     % (row["model"], row["in_sample_mse"], row["in_sample_mae"],
                        row["holdout_mse"], row["holdout_mae"], row["parameters"]))
    lines.append("")
    if best is not None:
        lines.append("Best model by hold-out MAE: %s" % best["model"])
    write_lines(path, lines)
    return {"rows": rows, "best_model": best["model"] if best else None, "cut": cut}


def run_sensitivity(seir_config, csv_path, summary_path, factors=SENSITIVITY_FACTORS):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter in SENSITIVITY_PARAMETERS is scaled by ``factors``. Results are written
    to ``csv_path``; elasticities (relative output change per relative parameter change,
    between the smallest and largest factor) are written to ``summary_path``.
    """
    base = SEIRModel(seir_config)
    population = float(base.N)
    rows = []
    for name in SENSITIVITY_PARAMETERS:
        base_value = float(getattr(base, name))
        for factor in factors:
            cfg = dict(seir_config)
            cfg[name] = base_value * factor
            result = SEIRModel(cfg).run_simulation()
            peak_index = int(np.argmax(result["I"]))
            rows.append({
                "parameter": name,
                "factor": factor,
                "value": base_value * factor,
                "R0_basic": result["R0_basic"],
                "peak_infected": float(result["I"][peak_index]),
                "peak_day": peak_index,
                "final_size": float(population - result["S"][-1]),
                "final_recovered": float(result["R"][-1]),
            })
    table = pd.DataFrame(rows)
    table.to_csv(csv_path, index=False)

    lo, hi = min(factors), max(factors)
    base_factor = 1.0

    def metric(name, factor, column):
        subset = table[(table["parameter"] == name) & (np.isclose(table["factor"], factor))]
        return float(subset[column].iloc[0])

    elasticity = {}
    for name in SENSITIVITY_PARAMETERS:
        elasticity[name] = {}
        for column in ("peak_infected", "peak_day", "final_size"):
            out_base = metric(name, base_factor, column)
            out_lo = metric(name, lo, column)
            out_hi = metric(name, hi, column)
            if out_base == 0 or hi == lo:
                value = float("nan")
            else:
                value = ((out_hi - out_lo) / out_base) / (hi - lo)
            elasticity[name][column] = value

    most_influential = max(
        SENSITIVITY_PARAMETERS,
        key=lambda n: abs(elasticity[n]["final_size"])
        if not math.isnan(elasticity[n]["final_size"]) else -1.0)

    lines = [
        "Sensitivity analysis summary (SEIR model)",
        "Factors applied to each parameter: %s" % ", ".join(str(f) for f in factors),
        "Elasticity = relative change of the output per relative change of the parameter,",
        "computed between factors %.2f and %.2f." % (lo, hi),
        "",
    ]
    for name in SENSITIVITY_PARAMETERS:
        lines.append("%-6s base=%.5g  elasticity(peak_infected)=%.4f  elasticity(peak_day)=%.4f"
                     "  elasticity(final_size)=%.4f"
                     % (name, float(getattr(base, name)), elasticity[name]["peak_infected"],
                        elasticity[name]["peak_day"], elasticity[name]["final_size"]))
    lines.append("")
    lines.append("Most influential parameter on final epidemic size: %s" % most_influential)
    write_lines(summary_path, lines)
    return {"elasticity": elasticity, "most_influential": most_influential, "csv": csv_path}


def _latent_rhs(y, t, N, beta, sigma, gamma, r, latent_factor):
    """SEIR right-hand side where exposed individuals are infectious with weight latent_factor."""
    S, E, I, R = y
    new_infections = beta * r * S * (I + latent_factor * E) / N
    return [-new_infections, new_infections - sigma * E, sigma * E - gamma * I, gamma * I]


def simulate_latent_variant(model, latent_factor):
    """Integrate the SEIR equations with exposed-period infectiousness ``latent_factor``."""
    return integrate_ode(
        _latent_rhs, [model.S0, model.E0, model.I0, model.R0], model.days, model.dt,
        args=(float(model.N), float(model.beta), float(model.sigma), float(model.gamma),
              float(model.r), float(latent_factor)))


def _variant_metrics(sol, population, beta, sigma, gamma, r, factor):
    peak_index = int(np.argmax(sol[:, 2]))
    if gamma > 0:
        r0 = beta * r * (1.0 / gamma + factor / sigma) if sigma > 0 else float("nan")
    else:
        r0 = float("inf")
    return {
        "R0": r0,
        "peak_infected": float(sol[peak_index, 2]),
        "peak_day": peak_index,
        "final_size": float(population - sol[-1, 0]),
        "final_recovered": float(sol[-1, 3]),
    }


def compare_latent_infectiousness(seir_config, path, latent_factor=1.0):
    """Compare SEIR with and without infectiousness during the incubation (latent) period."""
    model = SEIRModel(seir_config)
    baseline = model.run_simulation()
    sol_without = simulate_latent_variant(model, 0.0)
    consistency = float(np.max(np.abs(sol_without[:, 2] - baseline["I"])))
    sol_with = simulate_latent_variant(model, latent_factor)

    population = float(model.N)
    args = (population, float(model.beta), float(model.sigma), float(model.gamma),
            float(model.r))
    without = _variant_metrics(sol_without, *args, 0.0)
    with_latent = _variant_metrics(sol_with, *args, latent_factor)

    lines = [
        "Latent-period infectiousness comparison (SEIR model)",
        "Without: exposed individuals are not infectious (standard SEIR).",
        "With: exposed individuals are infectious with relative weight %.2f." % latent_factor,
        "R0 formula: beta*r*(1/gamma + f/sigma), f = relative infectiousness.",
        "",
        "%-22s %10s %12s %10s %14s %16s" % ("Scenario", "R0", "peak_I", "peak_day",
                                             "final_size", "final_recovered"),
    ]
    for label, metrics in (("without_latent", without), ("with_latent", with_latent)):
        lines.append("%-22s %10.4f %12.2f %10d %14.2f %16.2f"
                     % (label, metrics["R0"], metrics["peak_infected"], metrics["peak_day"],
                        metrics["final_size"], metrics["final_recovered"]))
    lines.append("")
    lines.append("Consistency check: max |I(model) - I(variant with f=0)| = %.3e" % consistency)
    write_lines(path, lines)
    return {"without_latent": without, "with_latent": with_latent,
            "consistency": consistency}


def compare_isolation_strategies(spatial_config, seeds, path):
    """Run the spatial model under four isolation strategies, averaged over ``seeds``."""
    cfg = merge_config(SPATIAL_DEFAULTS, spatial_config)
    strategies = {
        "no_isolation": (0.0, 0.0),
        "exposed_isolation_only": (float(cfg["v1"]), 0.0),
        "infectious_isolation_only": (0.0, float(cfg["v2"])),
        "combined": (float(cfg["v1"]), float(cfg["v2"])),
    }
    results = {}
    for label, (v1, v2) in strategies.items():
        runs = []
        for seed in seeds:
            np.random.seed(int(seed))
            run_cfg = dict(cfg)
            run_cfg["v1"] = v1
            run_cfg["v2"] = v2
            model = SpatialBrownianModel(run_cfg)
            res = model.run_simulation()
            peak_index = int(np.argmax(res["I"]))
            runs.append({
                "peak_infected": float(res["I"][peak_index]),
                "peak_day": float(peak_index),
                "total_infected": float(model.num_individuals - res["S"][-1]),
                "final_recovered": float(res["R"][-1]),
                "max_isolated": float(np.max(res["isolated"])),
            })
        results[label] = {key: float(np.mean([run[key] for run in runs]))
                          for key in runs[0]}

    baseline_total = results["no_isolation"]["total_infected"]
    for label in results:
        total = results[label]["total_infected"]
        results[label]["reduction_vs_no_isolation_percent"] = (
            100.0 * (1.0 - total / baseline_total) if baseline_total > 0 else float("nan"))

    lines = [
        "Isolation strategy comparison (spatial Brownian model)",
        "Averages over seeds: %s" % ", ".join(str(s) for s in seeds),
        "",
        "%-26s %10s %10s %14s %14s %14s %12s" % (
            "Strategy", "peak_I", "peak_day", "total_infect", "final_recov",
            "max_isolated", "reduction%"),
    ]
    for label, metrics in results.items():
        lines.append("%-26s %10.1f %10.1f %14.1f %14.1f %14.1f %12.2f" % (
            label, metrics["peak_infected"], metrics["peak_day"],
            metrics["total_infected"], metrics["final_recovered"],
            metrics["max_isolated"], metrics["reduction_vs_no_isolation_percent"]))
    write_lines(path, lines)
    return results


def _fmt(value):
    if isinstance(value, float):
        return "%.6g" % value
    return str(value)


def write_analysis_summary(path, context):
    """Write the brief analysis report to ``path`` from the collected results in ``context``."""
    lines = ["ANALYSIS SUMMARY", "=" * 70, ""]

    lines.append("1. Data integrity and column matching")
    if "match_accuracy" in context:
        lines.append("   Required-field mapping accuracy: %.1f%%"
                     % (100.0 * context["match_accuracy"]))
        for raw, canonical in context.get("column_mapping", {}).items():
            lines.append("   column '%s' -> '%s'" % (raw, canonical))
        for key, value in context.get("integrity", {}).items():
            lines.append("   %s: %s" % (key, _fmt(value)))
    else:
        lines.append("   not available (data stage did not complete)")
    lines.append("")

    lines.append("2. Model fit assessment and parameter estimation")
    fits = context.get("fits", {})
    if fits:
        for name in ("SI", "SIR", "SEIR"):
            fit = fits.get(name)
            if fit is None:
                lines.append("   %s: not available" % name)
                continue
            params = ", ".join("%s=%.5g" % (n, v) for n, v in
                               zip(fit["parameter_names"], fit["parameter_values"]))
            lines.append("   %s: %s; fit RMSE(I)=%.2f, MAE(I)=%.2f, converged=%s"
                         % (name, params, fit["rmse"]["I"], fit["mae"]["I"], fit["success"]))
    else:
        lines.append("   not available")
    lines.append("   Details: results/parameter_estimation.txt")
    lines.append("")

    lines.append("3. Prediction accuracy across models")
    comparison = context.get("comparison")
    if comparison:
        for row in comparison["rows"]:
            lines.append("   %s: in-sample MAE=%.2f, hold-out MAE=%.2f, hold-out MSE=%.2f"
                         % (row["model"], row["in_sample_mae"], row["holdout_mae"],
                            row["holdout_mse"]))
        lines.append("   Best model by hold-out MAE: %s" % comparison["best_model"])
    else:
        lines.append("   not available")
    lines.append("")

    lines.append("4. Sensitivity analysis (SEIR)")
    sensitivity = context.get("sensitivity")
    if sensitivity:
        for name, values in sensitivity["elasticity"].items():
            lines.append("   %s: elasticity(final_size)=%.4f, elasticity(peak_infected)=%.4f"
                         % (name, values["final_size"], values["peak_infected"]))
        lines.append("   Most influential parameter: %s" % sensitivity["most_influential"])
    else:
        lines.append("   not available")
    lines.append("")

    lines.append("5. Latent-period infectiousness")
    latent = context.get("latent")
    if latent:
        for label in ("without_latent", "with_latent"):
            metrics = latent[label]
            lines.append("   %s: R0=%.4f, peak_I=%.2f (day %d), final_size=%.2f"
                         % (label, metrics["R0"], metrics["peak_infected"],
                            metrics["peak_day"], metrics["final_size"]))
    else:
        lines.append("   not available")
    lines.append("")

    lines.append("6. Isolation effects")
    isolation = context.get("isolation")
    if isolation:
        for key, value in isolation.items():
            lines.append("   %s: %s" % (key, _fmt(value)))
    else:
        lines.append("   ODE isolation model: not available")
    strategies = context.get("spatial_strategies")
    if strategies:
        for label, metrics in strategies.items():
            lines.append("   spatial %s: total infected=%.1f, peak_I=%.1f, reduction=%.2f%%"
                         % (label, metrics["total_infected"], metrics["peak_infected"],
                            metrics["reduction_vs_no_isolation_percent"]))
    else:
        lines.append("   spatial strategies: not available")
    lines.append("")

    lines.append("7. Consistency checks (max relative deviation of compartment sums)")
    consistency = context.get("consistency", {})
    if consistency:
        for name, value in consistency.items():
            status = "PASS" if value < 1e-6 else "CHECK"
            lines.append("   %s: %.3e [%s]" % (name, value, status))
    else:
        lines.append("   not available")
    lines.append("")

    lines.append("8. Conclusions")
    if comparison and comparison.get("best_model"):
        lines.append("   The %s model gives the best hold-out accuracy on the observed data."
                     % comparison["best_model"])
    if latent:
        lines.append("   Infectiousness during the latent period raises R0 from %.2f to %.2f."
                     % (latent["without_latent"]["R0"], latent["with_latent"]["R0"]))
    if isolation and "reduction_percent" in isolation:
        lines.append("   Isolation measures reduce the cumulative infections by %.2f%% (ODE model)."
                     % isolation["reduction_percent"])
    if strategies:
        lines.append("   Combined isolation reduces spatial total infections by %.2f%%."
                     % strategies["combined"]["reduction_vs_no_isolation_percent"])
    write_lines(path, lines)
    return path
