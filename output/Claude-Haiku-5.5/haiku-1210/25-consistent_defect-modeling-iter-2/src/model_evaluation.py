"""Sensitivity analysis, prediction error metrics, model comparison and
latent-period and isolation-strategy studies."""

import logging
import os

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import ISOLATION_STRATEGIES, SpatialBrownianModel
from utils import write_csv, write_lines

logger = logging.getLogger(__name__)


def compute_errors(observed, predicted):
    """Return (MSE, MAE) between observed and predicted series (aligned at start)."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(obs.size, pred.size)
    if n == 0:
        raise ValueError("cannot compute errors on empty series")
    diff = pred[:n] - obs[:n]
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def _seir_metrics(model, result):
    """Peak infectious count, peak day, final size and basic R0 of an SEIR run."""
    infectious = result["I"]
    return {
        "peak_infected": float(infectious.max()),
        "peak_day": int(np.argmax(infectious)),
        "final_size": float(model.N - result["S"][-1]),
        "r0_basic": float(model.R0_basic),
    }


def _percent_change(new, base):
    if base == 0:
        return float("nan")
    return 100.0 * (new - base) / base


def run_sensitivity_analysis(base_config, ratios, csv_path, summary_path):
    """Perturb each SEIR parameter by the given ratios and record the outcome.

    Writes the full table to ``csv_path`` and an elasticity summary to
    ``summary_path``. Returns the summary lines.
    """
    base_model = SEIRModel(base_config)
    base_metrics = _seir_metrics(base_model, base_model.run_simulation())
    rows = [{
        "parameter": "baseline", "ratio": 1.0, "value": None,
        "peak_infected": base_metrics["peak_infected"],
        "peak_day": base_metrics["peak_day"],
        "final_size": base_metrics["final_size"],
        "r0_basic": base_metrics["r0_basic"],
        "peak_change_pct": 0.0, "final_size_change_pct": 0.0,
    }]
    parameters = ("beta", "sigma", "gamma", "r")
    for name in parameters:
        base_value = float(base_config[name])
        for ratio in ratios:
            cfg = dict(base_config)
            cfg[name] = base_value * float(ratio)
            model = SEIRModel(cfg)
            metrics = _seir_metrics(model, model.run_simulation())
            rows.append({
                "parameter": name, "ratio": float(ratio), "value": cfg[name],
                "peak_infected": metrics["peak_infected"],
                "peak_day": metrics["peak_day"],
                "final_size": metrics["final_size"],
                "r0_basic": metrics["r0_basic"],
                "peak_change_pct": _percent_change(metrics["peak_infected"],
                                                   base_metrics["peak_infected"]),
                "final_size_change_pct": _percent_change(metrics["final_size"],
                                                         base_metrics["final_size"]),
            })
    frame = pd.DataFrame(rows)
    write_csv(csv_path, frame)

    lines = ["Sensitivity analysis summary (SEIR model)", ""]
    lines.append(f"Baseline: peak infected = {base_metrics['peak_infected']:.2f}, "
                 f"final size = {base_metrics['final_size']:.2f}, "
                 f"R0 = {base_metrics['r0_basic']:.4f}")
    lines.append("")
    for name in parameters:
        subset = frame[(frame["parameter"] == name)]
        if subset.empty:
            continue
        extreme = subset.loc[subset["ratio"].sub(1.0).abs().idxmax()]
        delta = float(extreme["ratio"]) - 1.0
        if delta == 0:
            continue
        elasticity_peak = float(extreme["peak_change_pct"]) / (delta * 100.0)
        elasticity_size = float(extreme["final_size_change_pct"]) / (delta * 100.0)
        lines.append(
            f"{name}: at ratio {extreme['ratio']:.2f}, peak infected changes "
            f"{extreme['peak_change_pct']:+.2f}% (elasticity {elasticity_peak:+.3f}), "
            f"final size changes {extreme['final_size_change_pct']:+.2f}% "
            f"(elasticity {elasticity_size:+.3f})"
        )
    ranked = sorted(parameters, key=lambda p: abs(float(
        frame[frame["parameter"] == p]["peak_change_pct"].abs().max() or 0.0)), reverse=True)
    lines.append("")
    lines.append("Parameters ranked by influence on peak infected: " + ", ".join(ranked))
    write_lines(summary_path, lines)
    return lines


def run_model_comparison(observed_i, observed_r, population, sir_fit, seir_fit, output_path):
    """Compare SI, SIR and SEIR predictions of infectious counts against the data.

    The SI model is the SIR model with gamma = 0. Returns a dict with MSE, MAE
    per model and the name of the best model.
    """
    obs_i = np.asarray(observed_i, dtype=float)
    obs_r = np.asarray(observed_r, dtype=float)
    days = int(obs_i.size) - 1
    if days < 1:
        raise ValueError("at least two observations are needed for comparison")
    n_pop = int(round(population))
    i0 = max(int(round(obs_i[0])), 1)
    r0 = max(int(round(obs_r[0])), 0)

    si_model = SIRModel({
        "N": n_pop, "beta": float(sir_fit.fitted_beta), "gamma": 0.0,
        "S0": n_pop - i0, "I0": i0, "R0": 0, "days": days, "dt": 0.1,
    })
    sir_model = SIRModel({
        "N": n_pop, "beta": float(sir_fit.fitted_beta), "gamma": float(sir_fit.fitted_gamma),
        "S0": n_pop - i0 - r0, "I0": i0, "R0": r0, "days": days, "dt": 0.1,
    })
    seir_model = SEIRModel({
        "N": n_pop, "beta": float(seir_fit.fitted_beta), "sigma": float(seir_fit.fitted_sigma),
        "gamma": float(seir_fit.fitted_gamma), "r": 1.0,
        "S0": n_pop - i0 - r0, "E0": 0, "I0": i0, "R0": r0, "days": days, "dt": 0.1,
    })
    predictions = {
        "SI": si_model.run_simulation()["I"],
        "SIR": sir_model.run_simulation()["I"],
        "SEIR": seir_model.run_simulation()["I"],
    }

    metrics = {}
    for name, pred in predictions.items():
        mse, mae = compute_errors(obs_i, pred)
        metrics[name] = {"mse": mse, "mae": mae, "rmse": float(np.sqrt(mse))}
    best = min(metrics, key=lambda name: metrics[name]["mse"])

    lines = ["Model comparison: predicted vs observed infectious counts (Hubei)", ""]
    lines.append(f"{'model':<8}{'MSE':>18}{'MAE':>18}{'RMSE':>18}")
    for name, values in metrics.items():
        lines.append(f"{name:<8}{values['mse']:>18.6g}{values['mae']:>18.6g}{values['rmse']:>18.6g}")
    lines.append("")
    lines.append(f"Best model by MSE: {best}")
    write_lines(output_path, lines)
    return {"metrics": metrics, "best_model": best, "report": lines}


def run_latent_period_comparison(base_config, transmission_factor, output_path):
    """Compare SEIR outcomes with and without infectiousness in the latent period."""
    outcomes = {}
    for label, flag in (("without_latent_infectiousness", False),
                        ("with_latent_infectiousness", True)):
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = flag
        cfg["latent_transmission_factor"] = float(transmission_factor)
        model = SEIRModel(cfg)
        outcomes[label] = _seir_metrics(model, model.run_simulation())

    without = outcomes["without_latent_infectiousness"]
    with_latent = outcomes["with_latent_infectiousness"]
    lines = ["Latent period infectiousness comparison (SEIR model)", ""]
    lines.append(f"latent transmission factor = {float(transmission_factor)}")
    for label, metrics in outcomes.items():
        lines.append(f"{label}:")
        lines.append(f"  peak infected = {metrics['peak_infected']:.2f} "
                     f"at day {metrics['peak_day']}")
        lines.append(f"  final size    = {metrics['final_size']:.2f}")
        lines.append(f"  R0 (basic)    = {metrics['r0_basic']:.4f}")
    lines.append("")
    lines.append(f"Peak infected change: "
                 f"{_percent_change(with_latent['peak_infected'], without['peak_infected']):+.2f}%")
    lines.append(f"Final size change: "
                 f"{_percent_change(with_latent['final_size'], without['final_size']):+.2f}%")
    write_lines(output_path, lines)
    return {"outcomes": outcomes, "report": lines}


def analyze_isolation_strategies(spatial_config, output_path, strategies=None):
    """Run the spatial model under each isolation strategy and compare outcomes.

    Returns the list of result rows (dicts). Writes a text table to output_path.
    """
    strategies = strategies or ISOLATION_STRATEGIES
    population = int(spatial_config["num_individuals"])
    rows = []
    for key, strategy in strategies.items():
        cfg = dict(spatial_config)
        cfg.update({
            "v1": strategy.exposed_isolation_rate,
            "v2": strategy.infectious_isolation_rate,
            "isolation_duration": strategy.isolation_duration_days,
        })
        model = SpatialBrownianModel(cfg)
        result = model.run_simulation()
        ever_infected = population - int(result["S"][-1])
        rows.append({
            "strategy": key,
            "peak_infectious": int(result["I"].max()),
            "peak_day": int(np.argmax(result["I"])),
            "total_infected": ever_infected,
            "final_recovered": int(result["R"][-1]),
            "mean_isolated": float(result["isolated"].mean()),
        })
        logger.info("Isolation strategy %s: total infected %d", key, ever_infected)

    baseline = next((row for row in rows if row["strategy"] == "no_isolation"), rows[0])
    for row in rows:
        if baseline["total_infected"] > 0:
            row["total_reduction_pct"] = 100.0 * (
                1.0 - row["total_infected"] / baseline["total_infected"])
        else:
            row["total_reduction_pct"] = 0.0

    lines = ["Spatial Brownian model: isolation strategy comparison", ""]
    lines.append(f"{'strategy':<18}{'peak_I':>8}{'peak_day':>10}{'total_inf':>11}"
                 f"{'final_R':>9}{'mean_iso':>10}{'reduction%':>12}")
    for row in rows:
        lines.append(f"{row['strategy']:<18}{row['peak_infectious']:>8}{row['peak_day']:>10}"
                     f"{row['total_infected']:>11}{row['final_recovered']:>9}"
                     f"{row['mean_isolated']:>10.1f}{row['total_reduction_pct']:>12.2f}")
    write_lines(output_path, lines)
    return rows


def write_analysis_summary(path, sections):
    """Write the analysis report. ``sections`` is a list of (title, lines) pairs."""
    lines = ["Analysis summary", "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    return write_lines(path, lines)
