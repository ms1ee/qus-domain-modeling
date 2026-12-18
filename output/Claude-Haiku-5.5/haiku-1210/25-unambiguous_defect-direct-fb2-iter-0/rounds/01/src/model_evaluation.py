"""Model evaluation: prediction errors, sensitivity, latent-period and
spatial isolation comparisons."""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
ISOLATION_STRATEGIES = (
    ("no_isolation", 0.0, 0.0),
    ("exposed_isolation", 1.0 / 5.0, 0.0),
    ("infectious_isolation", 0.0, 1.0 / 3.0),
    ("combined_isolation", 1.0 / 5.0, 1.0 / 3.0),
)


def _pct_change(new, base):
    return 0.0 if base == 0 else (new - base) / base * 100.0


def prediction_errors(observed, predicted):
    """Return MSE and MAE between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series differ in length")
    diff = pred - obs
    return {"MSE": float(np.mean(diff ** 2)),
            "MAE": float(np.mean(np.abs(diff)))}


def compare_models(predictions, daily, output_path):
    """Compare fitted models on the observed I and R series.

    ``predictions`` maps model name -> dict of variable arrays ("I", "R").
    Returns (DataFrame, best_model_name). The best model minimises MAE on I.
    """
    observed = {"I": daily["I"].to_numpy(dtype=float),
                "R": daily["R"].to_numpy(dtype=float)}
    rows = []
    for name, pred in predictions.items():
        row = {"model": name}
        for var in ("I", "R"):
            if var in pred:
                errs = prediction_errors(observed[var], pred[var])
                row[f"MSE_{var}"] = errs["MSE"]
                row[f"MAE_{var}"] = errs["MAE"]
            else:
                row[f"MSE_{var}"] = float("nan")
                row[f"MAE_{var}"] = float("nan")
        rows.append(row)
    df = pd.DataFrame(rows)
    best = None
    if not df.empty:
        best = str(df.loc[df["MAE_I"].idxmin(), "model"])

    lines = ["Model comparison: prediction accuracy on Hubei data",
             "=" * 60, df.to_string(index=False, float_format="%.2f"), ""]
    if best is not None:
        lines.append(f"Conclusion: {best} has the lowest MAE on the active "
                     "case series I.")
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return df, best


def simulate_seir_metrics(config):
    """Run the SEIR model and return summary metrics."""
    result = SEIRModel(config).run_simulation()
    peak_idx = int(np.argmax(result["I"]))
    return {
        "R0_basic": float(result["R0_basic"]),
        "peak_infected": float(result["I"][peak_idx]),
        "peak_day": float(result["time"][peak_idx]),
        "final_recovered": float(result["R"][-1]),
        "final_susceptible": float(result["S"][-1]),
    }


def run_sensitivity_analysis(base_config, perturbations, output_csv):
    """One-at-a-time sensitivity of SEIR outcomes to beta, sigma, gamma, r.

    Writes a CSV file and returns the DataFrame.
    """
    base_metrics = simulate_seir_metrics(base_config)
    rows = []
    for param in SENSITIVITY_PARAMETERS:
        if param not in base_config:
            continue
        base_value = float(base_config[param])
        levels = [0.0] + [p for p in perturbations if p != 0]
        for pert in levels:
            cfg = dict(base_config)
            cfg[param] = base_value * (1.0 + pert)
            try:
                metrics = simulate_seir_metrics(cfg)
            except ValueError as exc:
                logger.warning("Sensitivity case %s %+g skipped: %s",
                               param, pert, exc)
                continue
            row = {"parameter": param, "base_value": base_value,
                   "perturbation_pct": pert * 100.0,
                   "value": cfg[param], **metrics}
            row["peak_change_pct"] = _pct_change(
                metrics["peak_infected"], base_metrics["peak_infected"])
            row["final_size_change_pct"] = _pct_change(
                metrics["final_recovered"], base_metrics["final_recovered"])
            rows.append(row)
    df = pd.DataFrame(rows)
    output_csv = Path(output_csv)
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_csv, index=False, float_format="%.6g")
    return df


def write_sensitivity_summary(df, path):
    """Write elasticities (% change in output per % change in input).

    Returns a list of (parameter, peak elasticity, final-size elasticity)
    sorted by absolute peak elasticity.
    """
    ranking = []
    for param in SENSITIVITY_PARAMETERS:
        sub = df[(df["parameter"] == param) & (df["perturbation_pct"] != 0)]
        if sub.empty:
            continue
        peak_el = float(np.mean(sub["peak_change_pct"]
                                / sub["perturbation_pct"]))
        final_el = float(np.mean(sub["final_size_change_pct"]
                                 / sub["perturbation_pct"]))
        ranking.append((param, peak_el, final_el))
    ranking.sort(key=lambda item: abs(item[1]), reverse=True)
    lines = ["Sensitivity analysis summary (SEIR model)", "=" * 60,
             "Elasticity = mean % change of output / % change of input.", ""]
    for param, peak_el, final_el in ranking:
        lines.append(f"{param}: peak elasticity = {peak_el:+.3f}, "
                     f"final-size elasticity = {final_el:+.3f}")
    if ranking:
        lines.append("")
        lines.append(f"Most influential parameter on the epidemic peak: "
                     f"{ranking[0][0]}")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return ranking


def run_latent_period_comparison(base_config, output_path,
                                 levels=(0.0, 0.5, 1.0)):
    """Compare SEIR outcomes with different latent-period infectiousness."""
    rows = []
    for level in levels:
        cfg = dict(base_config)
        cfg["infectiousness_E"] = level
        metrics = simulate_seir_metrics(cfg)
        label = ("without latent infectiousness" if level == 0
                 else "with latent infectiousness")
        rows.append({"latent_infectiousness": level, "label": label,
                     **metrics})
    base = rows[0]
    for row in rows:
        row["peak_change_vs_none_pct"] = _pct_change(
            row["peak_infected"], base["peak_infected"])
        row["final_change_vs_none_pct"] = _pct_change(
            row["final_recovered"], base["final_recovered"])
    df = pd.DataFrame(rows)
    lines = ["Latent-period infectiousness comparison (SEIR model)",
             "=" * 60, df.to_string(index=False, float_format="%.4f"), ""]
    lines.append("Positive change values mean more infections than the "
                 "baseline with no latent-period infectiousness.")
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return df


def run_spatial_isolation_analysis(base_config, output_path):
    """Compare isolation strategies in the spatial Brownian model."""
    rows = []
    n_total = int(base_config["num_individuals"])
    for name, v1, v2 in ISOLATION_STRATEGIES:
        cfg = dict(base_config)
        cfg.update(v1=v1, v2=v2)
        result = SpatialBrownianModel(cfg).run_simulation()
        peak_idx = int(np.argmax(result["I"]))
        rows.append({
            "strategy": name,
            "v1": v1,
            "v2": v2,
            "peak_infected": float(result["I"][peak_idx]),
            "peak_day": float(result["time"][peak_idx]),
            "total_infected": float(n_total - result["S"][-1]),
            "final_recovered": float(result["R"][-1]),
            "max_isolated": float(result["isolated"].max()),
        })
    base_total = rows[0]["total_infected"]
    for row in rows:
        row["total_reduction_pct"] = -_pct_change(row["total_infected"],
                                                  base_total)
    df = pd.DataFrame(rows)
    lines = ["Spatial isolation strategy analysis (Brownian model)",
             "=" * 60, df.to_string(index=False, float_format="%.3f"), ""]
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return df
