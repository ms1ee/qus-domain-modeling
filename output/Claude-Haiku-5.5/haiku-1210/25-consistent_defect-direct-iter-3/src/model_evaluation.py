"""Model evaluation: prediction errors, sensitivity analysis, latent-period and
isolation comparisons (both epidemic-level and spatial)."""

import math

import numpy as np
import pandas as pd

from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from utils import ensure_dir, get_logger, write_lines

logger = get_logger(__name__)


def mse(observed, predicted):
    """Mean squared error between two equal-length sequences."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    return float(np.mean((obs - pred) ** 2))


def mae(observed, predicted):
    """Mean absolute error between two equal-length sequences."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    return float(np.mean(np.abs(obs - pred)))


def compare_models(observed, predictions):
    """Compute MSE and MAE of each model for observed I and R. Returns a list of rows."""
    rows = []
    for name, predicted in predictions.items():
        row = {"model": name}
        for var in ("I", "R"):
            if var in predicted and var in observed:
                n = min(len(observed[var]), len(predicted[var]))
                row[f"MSE_{var}"] = mse(observed[var][:n], predicted[var][:n])
                row[f"MAE_{var}"] = mae(observed[var][:n], predicted[var][:n])
            else:
                row[f"MSE_{var}"] = math.nan
                row[f"MAE_{var}"] = math.nan
        rows.append(row)
    return rows


def write_model_comparison(rows, path):
    """Write the model comparison table and a conclusion to a text file."""
    lines = ["Model prediction accuracy (observed vs. fitted, counts of persons)", ""]
    lines.append(f"{'model':<8}{'MSE_I':>18}{'MAE_I':>16}{'MSE_R':>18}{'MAE_R':>16}")
    for row in rows:
        lines.append(
            f"{row['model']:<8}{row['MSE_I']:>18.4f}{row['MAE_I']:>16.4f}"
            f"{row['MSE_R']:>18.4f}{row['MAE_R']:>16.4f}"
        )
    valid = [row for row in rows if not math.isnan(row["MSE_I"])]
    lines.append("")
    if valid:
        best = min(valid, key=lambda row: row["MSE_I"])
        lines.append(f"Conclusion: lowest MSE for active infections I is the {best['model']} model.")
    else:
        lines.append("Conclusion: no model produced valid predictions.")
    write_lines(path, lines)
    return path


def _seir_metrics(result, population):
    """Peak infection, peak day, final size and basic R0 for a SEIR result."""
    infected = result["I"]
    removed = result["R"]
    return {
        "peak_infected": float(np.max(infected)),
        "peak_day": int(np.argmax(infected)),
        "final_recovered": float(removed[-1]),
        "final_attack_rate": float(removed[-1] / population),
        "R0_basic": float(result["R0_basic"]),
    }


def run_sensitivity_analysis(base_config, csv_path, summary_path, parameters, factors):
    """One-at-a-time sensitivity analysis of SEIR outputs.

    Each parameter is multiplied by each factor. The elasticity index uses the
    central difference between factors 0.9 and 1.1 relative to the base run.
    """
    factors = tuple(factors)
    for needed in (0.9, 1.0, 1.1):
        if not any(math.isclose(f, needed) for f in factors):
            raise ValueError(f"sensitivity factors must include {needed}")
    population = base_config["N"]
    rows = []
    for name in parameters:
        base_value = float(base_config[name])
        for factor in factors:
            cfg = dict(base_config)
            cfg[name] = base_value * factor
            metrics = _seir_metrics(SEIRModel(cfg).run_simulation(), population)
            rows.append({"parameter": name, "factor": factor, "value": cfg[name], **metrics})
    table = pd.DataFrame(rows)
    table.to_csv(ensure_dir(_parent(csv_path)) / _name(csv_path), index=False)

    summary = ["Sensitivity analysis of the SEIR model", ""]
    summary.append("Elasticity index = ((Y(1.1) - Y(0.9)) / Y(1.0)) / 0.2")
    summary.append("")
    ranking = []
    for name in parameters:
        group = table[table["parameter"] == name]
        base = group[np.isclose(group["factor"], 1.0)].iloc[0]
        hi = group[np.isclose(group["factor"], 1.1)].iloc[0]
        lo = group[np.isclose(group["factor"], 0.9)].iloc[0]
        indices = {}
        for metric in ("peak_infected", "final_recovered"):
            denom = base[metric]
            indices[metric] = (
                ((hi[metric] - lo[metric]) / denom) / 0.2 if denom != 0 else math.nan
            )
        ranking.append((name, indices["peak_infected"], indices["final_recovered"]))
        summary.append(
            f"{name}: index(peak_infected)={indices['peak_infected']:.4f}, "
            f"index(final_recovered)={indices['final_recovered']:.4f}"
        )
    ranking.sort(key=lambda item: -abs(item[1]) if not math.isnan(item[1]) else 0.0)
    summary.append("")
    summary.append("Most influential parameter on peak infection: " + ranking[0][0])
    write_lines(summary_path, summary)
    return table


def _parent(path):
    from pathlib import Path

    return Path(path).parent


def _name(path):
    from pathlib import Path

    return Path(path).name


def latent_period_comparison(base_config, path, levels):
    """Compare SEIR runs with different infectiousness during the latent period."""
    rows = []
    for level in levels:
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = float(level)
        result = SEIRModel(cfg).run_simulation()
        metrics = _seir_metrics(result, base_config["N"])
        rows.append({"latent_infectiousness": float(level), **metrics})
    lines = [
        "Comparison of models with and without infectiousness during the incubation period",
        "latent_infectiousness = 0 means exposed individuals do not transmit (standard SEIR)",
        "",
        f"{'latent_inf':>10}{'peak_I':>14}{'peak_day':>10}{'final_R':>14}{'attack_rate':>14}",
    ]
    for row in rows:
        lines.append(
            f"{row['latent_infectiousness']:>10.2f}{row['peak_infected']:>14.2f}"
            f"{row['peak_day']:>10d}{row['final_recovered']:>14.2f}"
            f"{row['final_attack_rate']:>14.4f}"
        )
    if len(rows) >= 2:
        delta = rows[-1]["peak_infected"] - rows[0]["peak_infected"]
        lines.append("")
        lines.append(f"Change in peak infection from level 0 to {rows[-1]['latent_infectiousness']}: {delta:+.2f}")
    write_lines(path, lines)
    return rows


def run_isolation_comparison(isolation_config):
    """Run the isolation SEIR model without and with isolation measures."""
    baseline_cfg = dict(isolation_config, q=0.0, alpha=0.0)
    baseline = IsolationSEIRModel(baseline_cfg)
    baseline.solve_ode()
    isolated = IsolationSEIRModel(isolation_config)
    isolated.solve_ode()
    base_res = baseline.results()
    iso_res = isolated.results()
    summary = {
        "baseline_peak_I": float(np.max(base_res["I"])),
        "isolated_peak_I": float(np.max(iso_res["I"])),
        "baseline_final_R": float(base_res["R"][-1]),
        "isolated_final_R": float(iso_res["R"][-1]),
    }
    summary["peak_reduction_pct"] = (
        (summary["baseline_peak_I"] - summary["isolated_peak_I"]) / summary["baseline_peak_I"] * 100.0
        if summary["baseline_peak_I"] > 0
        else math.nan
    )
    return {"baseline": base_res, "isolated": iso_res, "summary": summary}


def run_spatial_isolation_comparison(spatial_config, seeds, path):
    """Average spatial outcomes with and without isolation over several random seeds."""
    scenarios = {
        "no_isolation": dict(spatial_config, v1=0.0, v2=0.0),
        "with_isolation": dict(spatial_config),
    }
    stats = {}
    for label, cfg in scenarios.items():
        peaks, attacks = [], []
        for seed in seeds:
            run_cfg = dict(cfg, seed=seed)
            result = SpatialBrownianModel(run_cfg).run_simulation()
            peaks.append(float(np.max(result["I"])))
            attacks.append(result["attack_rate"])
        stats[label] = {
            "mean_peak_I": float(np.mean(peaks)),
            "mean_attack_rate": float(np.mean(attacks)),
        }
    lines = ["Spatial Brownian SEIR model: inhibition effect of isolation", ""]
    for label, values in stats.items():
        lines.append(
            f"{label:<16} mean peak infectious = {values['mean_peak_I']:.2f}, "
            f"mean attack rate = {values['mean_attack_rate']:.4f}"
        )
    base = stats["no_isolation"]["mean_peak_I"]
    if base > 0:
        reduction = (base - stats["with_isolation"]["mean_peak_I"]) / base * 100.0
        lines.append("")
        lines.append(f"Peak reduction due to isolation: {reduction:.2f}%")
    write_lines(path, lines)
    return stats
