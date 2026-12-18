"""Model evaluation: sensitivity analysis, latent-period comparison and isolation strategy study.

Also contains small text-report helpers used to write result files.
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger("model_evaluation")

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r", "I0")
SENSITIVITY_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)
LATENT_INFECTIOUSNESS = (0.0, 0.5, 1.0)


def write_lines(path, lines):
    """Write a list of text lines to a file (UTF-8), creating parent folders."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_text_report(path, title, sections):
    """Write a titled report made of (heading, lines) sections."""
    lines = [title, "=" * len(title), ""]
    for heading, body in sections:
        lines.append(heading)
        lines.append("-" * len(heading))
        lines.extend(body)
        lines.append("")
    return write_lines(path, lines)


def _pct(new, base):
    """Percentage change; returns nan when the base value is zero."""
    if base == 0 or not np.isfinite(base):
        return float("nan")
    return 100.0 * (new - base) / base


def error_metrics(observed, predicted):
    """MSE, MAE and RMSE between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not np.any(mask):
        return {"MSE": float("nan"), "MAE": float("nan"), "RMSE": float("nan")}
    diff = pred[mask] - obs[mask]
    mse = float(np.mean(diff ** 2))
    return {"MSE": mse, "MAE": float(np.mean(np.abs(diff))), "RMSE": float(np.sqrt(mse))}


def scenario_metrics(result, population):
    """Peak infection, peak day and final epidemic size of an SEIR run."""
    infected = np.asarray(result["I"], dtype=float)
    time = np.asarray(result["time"], dtype=float)
    idx = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[idx]),
        "peak_day": float(time[idx]),
        "final_size": float(result["R"][-1]),
        "final_attack_rate": float(result["R"][-1] / population),
    }


def _run_seir(base_config, overrides):
    """Run the SEIR model with overridden parameters; S0 follows the initial compartments."""
    cfg = {key: value for key, value in base_config.items() if key != "S0"}
    cfg.update(overrides)
    if any(key in overrides for key in ("I0", "E0", "R0", "N")):
        cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
    model = SEIRModel(cfg)
    return model.run_simulation(), model


def run_sensitivity(base_config, csv_path, summary_path):
    """One-at-a-time sensitivity analysis of the SEIR model outputs.

    Each parameter is varied by the factors in SENSITIVITY_FACTORS. Writes a CSV
    with the outcomes and a summary with normalised elasticities
    (relative change of final size per relative change of parameter, ±10%).

    Returns:
        pandas.DataFrame with the sensitivity results.
    """
    population = base_config["N"]
    base_result, _ = _run_seir(base_config, {})
    base_metrics = scenario_metrics(base_result, population)

    rows = []
    for param in SENSITIVITY_PARAMETERS:
        base_value = float(base_config[param])
        for factor in SENSITIVITY_FACTORS:
            value = base_value * factor
            result, _ = _run_seir(base_config, {param: value})
            metrics = scenario_metrics(result, population)
            rows.append(
                {
                    "parameter": param,
                    "factor": factor,
                    "value": value,
                    **metrics,
                    "peak_change_pct": _pct(metrics["peak_infected"], base_metrics["peak_infected"]),
                    "final_size_change_pct": _pct(metrics["final_size"], base_metrics["final_size"]),
                }
            )
    df = pd.DataFrame(rows)
    Path(csv_path).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False, float_format="%.6g")

    elasticities = {}
    for param in SENSITIVITY_PARAMETERS:
        sub = df[df["parameter"] == param]
        low = sub[np.isclose(sub["factor"], 0.9)]["final_size"].iloc[0]
        high = sub[np.isclose(sub["factor"], 1.1)]["final_size"].iloc[0]
        base_fs = base_metrics["final_size"]
        if base_fs == 0:
            elasticities[param] = float("nan")
        else:
            elasticities[param] = ((high - low) / base_fs) / 0.2

    finite = {k: v for k, v in elasticities.items() if np.isfinite(v)}
    most_sensitive = max(finite, key=lambda k: abs(finite[k])) if finite else "n/a"

    lines = [
        f"Base case: peak infected = {base_metrics['peak_infected']:.2f} "
        f"on day {base_metrics['peak_day']:.1f}; final size = {base_metrics['final_size']:.2f}",
        "Elasticity of final epidemic size (relative change per relative change of parameter):",
    ]
    for param in SENSITIVITY_PARAMETERS:
        lines.append(f"  {param:6s}: {elasticities[param]:.4f}")
    lines.append(f"Most influential parameter: {most_sensitive}")
    lines.append("Full results: results/sensitivity_analysis.csv")
    write_text_report(summary_path, "Sensitivity analysis summary", [("Results", lines)])
    return df


def compare_latent_period(base_config, path, values=LATENT_INFECTIOUSNESS):
    """Compare SEIR dynamics with and without infectiousness during the incubation period.

    Returns:
        list of dicts with the metrics for each exposed infectiousness value.
    """
    population = base_config["N"]
    rows = []
    for eps in values:
        result, _ = _run_seir(base_config, {"exposed_infectiousness": eps})
        metrics = scenario_metrics(result, population)
        metrics["exposed_infectiousness"] = eps
        metrics["R0_basic"] = float(result["R0_basic"])
        rows.append(metrics)

    baseline = rows[0]
    lines = [
        "Comparison of SEIR models with and without incubation-period infectiousness",
        "exposed_infectiousness = 0 means exposed individuals are not infectious (standard SEIR).",
        "",
        f"{'epsilon':>8} {'R0':>8} {'peak_I':>12} {'peak_day':>10} {'final_size':>12} "
        f"{'peak_chg_%':>11} {'final_chg_%':>12}",
    ]
    for row in rows:
        lines.append(
            f"{row['exposed_infectiousness']:>8.2f} {row['R0_basic']:>8.3f} "
            f"{row['peak_infected']:>12.2f} {row['peak_day']:>10.1f} {row['final_size']:>12.2f} "
            f"{_pct(row['peak_infected'], baseline['peak_infected']):>11.2f} "
            f"{_pct(row['final_size'], baseline['final_size']):>12.2f}"
        )
    write_text_report(path, "Latent period infectiousness comparison", [("Results", lines)])
    return rows


def compare_spatial_strategies(base_config, strategies, path):
    """Run the spatial model under several isolation strategies and compare the outcomes.

    Returns:
        list of dicts with metrics per strategy, including the reduction of total infections
        relative to the first strategy (normally "no_isolation").
    """
    rows = []
    for name, overrides in strategies.items():
        cfg = {**base_config, **overrides, "frame_interval": 0}
        model = SpatialBrownianModel(cfg)
        hist = model.run_simulation()
        n_total = model.num_individuals
        infected = hist["I"]
        peak_idx = int(np.argmax(infected))
        rows.append(
            {
                "strategy": name,
                "v1": float(overrides.get("v1", base_config["v1"])),
                "v2": float(overrides.get("v2", base_config["v2"])),
                "peak_infected": float(infected[peak_idx]),
                "peak_day": float(hist["time"][peak_idx]),
                "total_infected": float(n_total - hist["S"][-1]),
                "final_recovered": float(hist["R"][-1]),
                "peak_isolated": float(np.max(hist["isolated"])),
            }
        )
    baseline_total = rows[0]["total_infected"]
    for row in rows:
        row["reduction_in_total_infections_pct"] = (
            100.0 * (1.0 - row["total_infected"] / baseline_total) if baseline_total > 0 else float("nan")
        )

    lines = [
        "Spatial Brownian model: inhibition effect of isolation strategies",
        f"Individuals = {base_config['num_individuals']}, grid = {base_config['grid_size']}x"
        f"{base_config['grid_size']}, days = {base_config['days']}, seed = {base_config['seed']}",
        "",
        f"{'strategy':<22} {'v1':>7} {'v2':>7} {'peak_I':>9} {'peak_day':>9} "
        f"{'total_inf':>10} {'peak_iso':>9} {'reduction_%':>12}",
    ]
    for row in rows:
        lines.append(
            f"{row['strategy']:<22} {row['v1']:>7.4f} {row['v2']:>7.4f} {row['peak_infected']:>9.1f} "
            f"{row['peak_day']:>9.1f} {row['total_infected']:>10.1f} {row['peak_isolated']:>9.1f} "
            f"{row['reduction_in_total_infections_pct']:>12.2f}"
        )
    write_text_report(path, "Spatial isolation strategy comparison", [("Results", lines)])
    return rows
