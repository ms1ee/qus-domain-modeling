"""Model evaluation: sensitivity analysis, prediction errors, model comparison,
latent-period comparison and isolation-strategy comparison."""

import logging
from datetime import datetime

import numpy as np
import pandas as pd

from models.base import merge_config
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from validation import require_positive

logger = logging.getLogger(__name__)


def _run(model_name, config):
    """Run the named compartmental model with ``config`` and return its result dict."""
    if model_name == "SIR":
        return SIRModel(config).run_simulation()
    if model_name == "SEIR":
        return SEIRModel(config).run_simulation()
    raise ValueError(f"unknown model {model_name!r}")


def _peak_summary(result, population):
    """Peak infected count, day of peak and final epidemic size (fraction of N)."""
    infected = np.asarray(result["I"], dtype=float)
    recovered = np.asarray(result["R"], dtype=float)
    return {
        "peak_infected": float(np.max(infected)),
        "peak_day": int(np.argmax(infected)),
        "final_size": float(recovered[-1] / population),
    }


def _percent_change(new, base):
    """Relative change in percent (0 when the base value is zero)."""
    if base == 0:
        return 0.0
    return (new - base) / abs(base) * 100.0


def prediction_errors(observed, predicted):
    """Return MSE and MAE between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same length")
    if obs.size == 0:
        raise ValueError("empty series")
    diff = obs - pred
    return {"mse": float(np.mean(diff ** 2)), "mae": float(np.mean(np.abs(diff)))}


def run_sensitivity_analysis(sir_config, seir_config, variation_percent, csv_path, summary_path):
    """One-at-a-time sensitivity analysis of peak infection and final size.

    Each parameter is varied by +/- variation_percent. Elasticities are computed with
    central differences: (relative change of output) / (relative change of parameter).

    Returns:
        list of dicts with model, parameter and elasticity values (sorted by |elasticity|).
    """
    variation = require_positive("variation_percent", variation_percent)
    specs = [("SIR", dict(sir_config), ["beta", "gamma"]),
             ("SEIR", dict(seir_config), ["beta", "sigma", "gamma", "r"])]
    rows = []
    elasticities = []
    for model_name, base_cfg, params in specs:
        base_summary = _peak_summary(_run(model_name, base_cfg), base_cfg["N"])
        rows.append({"model": model_name, "parameter": "baseline", "base_value": np.nan,
                     "variation_percent": 0.0, "parameter_value": np.nan,
                     "peak_infected": base_summary["peak_infected"],
                     "peak_day": base_summary["peak_day"],
                     "final_size": base_summary["final_size"],
                     "peak_change_percent": 0.0, "final_size_change_percent": 0.0})
        for name in params:
            base_value = float(base_cfg[name])
            evaluated = {}
            for direction in (-1.0, 1.0):
                cfg = dict(base_cfg)
                cfg[name] = base_value * (1.0 + direction * variation / 100.0)
                try:
                    summary = _peak_summary(_run(model_name, cfg), cfg["N"])
                except ValueError as exc:
                    logger.warning("Sensitivity run skipped (%s %s): %s", model_name, name, exc)
                    continue
                evaluated[direction] = (cfg[name], summary)
                rows.append({
                    "model": model_name, "parameter": name, "base_value": base_value,
                    "variation_percent": direction * variation,
                    "parameter_value": cfg[name],
                    "peak_infected": summary["peak_infected"],
                    "peak_day": summary["peak_day"],
                    "final_size": summary["final_size"],
                    "peak_change_percent": _percent_change(summary["peak_infected"],
                                                           base_summary["peak_infected"]),
                    "final_size_change_percent": _percent_change(summary["final_size"],
                                                                 base_summary["final_size"]),
                })
            if -1.0 in evaluated and 1.0 in evaluated and base_value != 0:
                x_minus, s_minus = evaluated[-1.0]
                x_plus, s_plus = evaluated[1.0]
                dx = (x_plus - x_minus) / base_value
                if dx != 0 and base_summary["peak_infected"] != 0:
                    dy = (s_plus["peak_infected"] - s_minus["peak_infected"]) / \
                        base_summary["peak_infected"]
                    elasticities.append({"model": model_name, "parameter": name,
                                         "elasticity_peak_infected": dy / dx})

    df = pd.DataFrame(rows)
    df.to_csv(csv_path, index=False)
    elasticities.sort(key=lambda item: abs(item["elasticity_peak_infected"]), reverse=True)
    _write_sensitivity_summary(summary_path, variation, elasticities)
    return elasticities


def _write_sensitivity_summary(path, variation, elasticities):
    """Write the ranked elasticity table to a text file."""
    lines = [
        "Sensitivity analysis summary",
        f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"Parameter variation: +/-{variation:.1f}%",
        "Elasticity = (relative change of peak infected) / (relative change of parameter)",
        "",
        "Ranked by absolute elasticity:",
    ]
    if not elasticities:
        lines.append("  no elasticities could be computed")
    for rank, item in enumerate(elasticities, start=1):
        lines.append(f"  {rank}. {item['model']} {item['parameter']}: "
                     f"{item['elasticity_peak_infected']:+.4f}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(path)


def compare_models(observed_e, observed_i, observed_r, population, sir_params, seir_params,
                   output_path):
    """Compare SIR and SEIR predictions with observed I and R series using MSE and MAE.

    Args:
        sir_params: dict with beta and gamma.
        seir_params: dict with beta_effective, sigma and gamma.

    Returns:
        dict with "metrics" (model -> {"I": ..., "R": ..., "combined": ...}) and "best".
    """
    obs_i = np.asarray(observed_i, dtype=float)
    obs_r = np.asarray(observed_r, dtype=float)
    obs_e = np.asarray(observed_e, dtype=float)
    days = int(obs_i.size) - 1
    if days < 1:
        raise ValueError("at least two observations are required")
    sir_cfg = {"N": population, "beta": sir_params["beta"], "gamma": sir_params["gamma"],
               "I0": obs_i[0], "R0": obs_r[0], "days": days, "dt": 1.0}
    seir_cfg = {"N": population, "beta": seir_params["beta_effective"], "r": 1.0,
                "sigma": seir_params["sigma"], "gamma": seir_params["gamma"],
                "E0": obs_e[0], "I0": obs_i[0], "R0": obs_r[0], "days": days, "dt": 1.0,
                "infectious_in_incubation": False}
    predictions = {"SIR": _run("SIR", sir_cfg), "SEIR": _run("SEIR", seir_cfg)}
    metrics = {}
    for name, pred in predictions.items():
        i_err = prediction_errors(obs_i, pred["I"])
        r_err = prediction_errors(obs_r, pred["R"])
        combined = prediction_errors(np.concatenate([obs_i, obs_r]),
                                     np.concatenate([pred["I"], pred["R"]]))
        metrics[name] = {"I": i_err, "R": r_err, "combined": combined}
    best = min(metrics, key=lambda name: metrics[name]["combined"]["mse"])

    lines = [
        "Model comparison: prediction accuracy against observed Hubei data",
        f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"Observed days: {obs_i.size}, population N: {population:.0f}",
        "",
        f"{'Model':<8}{'MSE(I)':>16}{'MAE(I)':>16}{'MSE(R)':>16}{'MAE(R)':>16}"
        f"{'MSE(I+R)':>18}{'MAE(I+R)':>16}",
    ]
    for name in ("SIR", "SEIR"):
        m = metrics[name]
        lines.append(f"{name:<8}{m['I']['mse']:>16.4g}{m['I']['mae']:>16.4g}"
                     f"{m['R']['mse']:>16.4g}{m['R']['mae']:>16.4g}"
                     f"{m['combined']['mse']:>18.4g}{m['combined']['mae']:>16.4g}")
    lines += ["", f"Best model (lowest combined MSE): {best}"]
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return {"metrics": metrics, "best": best}


def compare_latent_period(seir_config, output_path):
    """Compare SEIR runs with and without infectiousness during the incubation period."""
    base = merge_config(SEIRModel_defaults(), seir_config)
    with_latent = _peak_summary(_run("SEIR", dict(base, infectious_in_incubation=True)),
                                base["N"])
    without_latent = _peak_summary(_run("SEIR", dict(base, infectious_in_incubation=False)),
                                   base["N"])
    difference = with_latent["final_size"] - without_latent["final_size"]
    lines = [
        "Latent period comparison: infectiousness during incubation",
        f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
        f"{'Scenario':<32}{'Peak infected':>16}{'Peak day':>10}{'Final size':>14}",
        f"{'Exposed not infectious':<32}{without_latent['peak_infected']:>16.2f}"
        f"{without_latent['peak_day']:>10d}{without_latent['final_size']:>14.6f}",
        f"{'Exposed infectious':<32}{with_latent['peak_infected']:>16.2f}"
        f"{with_latent['peak_day']:>10d}{with_latent['final_size']:>14.6f}",
        "",
        f"Difference in final size (infectious minus non-infectious): {difference:+.6f}",
        f"Difference in peak infected: "
        f"{with_latent['peak_infected'] - without_latent['peak_infected']:+.2f}",
    ]
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return {"difference": difference, "with_latent": with_latent,
            "without_latent": without_latent}


def SEIRModel_defaults():
    """Return the default SEIR configuration values."""
    from models.seir_model import DEFAULT_CONFIG
    return dict(DEFAULT_CONFIG)


def compare_isolation_strategies(base_config, strategies, output_path):
    """Run the spatial model under several isolation strategies with the same seed.

    Returns:
        list of dicts with the metrics of each strategy.
    """
    rows = []
    total = None
    for strategy in strategies:
        cfg = dict(base_config)
        cfg.update(strategy.to_config())
        model = SpatialBrownianModel(cfg)
        total = model.num_individuals
        res = model.run_simulation()
        peak_index = int(np.argmax(res["I"]))
        rows.append({
            "strategy": strategy.name,
            "v1": strategy.exposed_isolation_rate,
            "v2": strategy.infectious_isolation_rate,
            "duration": strategy.isolation_duration_days,
            "peak_infected": float(res["I"][peak_index]),
            "peak_day": peak_index,
            "final_attack_rate": float((total - res["S"][-1]) / total),
            "max_isolated": float(np.max(res["isolated"])),
        })
    baseline = next((row for row in rows if row["v1"] == 0 and row["v2"] == 0), None)
    lines = [
        "Spatial isolation strategy comparison (Brownian motion model)",
        f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
        f"{'Strategy':<18}{'v1':>8}{'v2':>8}{'Duration':>10}{'Peak I':>10}"
        f"{'Peak day':>10}{'Attack rate':>14}{'Max isolated':>14}{'Peak reduction %':>18}",
    ]
    for row in rows:
        reduction = 0.0
        if baseline is not None and baseline["peak_infected"] > 0:
            reduction = (1.0 - row["peak_infected"] / baseline["peak_infected"]) * 100.0
        row["peak_reduction_percent"] = reduction
        lines.append(f"{row['strategy']:<18}{row['v1']:>8.3f}{row['v2']:>8.3f}"
                     f"{row['duration']:>10d}{row['peak_infected']:>10.1f}{row['peak_day']:>10d}"
                     f"{row['final_attack_rate']:>14.4f}{row['max_isolated']:>14.1f}"
                     f"{reduction:>18.2f}")
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return rows
