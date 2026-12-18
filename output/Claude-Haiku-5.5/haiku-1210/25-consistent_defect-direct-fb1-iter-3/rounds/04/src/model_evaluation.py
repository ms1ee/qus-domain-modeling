"""Model evaluation: prediction errors, sensitivity, latent-period and spatial comparisons."""

import logging
import math
import os

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from data_management import save_csv, write_text

logger = logging.getLogger("epidemic.evaluation")

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")

SPATIAL_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_isolation_only": {"v1": 1.0 / 5.0, "v2": 0.0},
    "infectious_isolation_only": {"v1": 0.0, "v2": 1.0 / 3.0},
    "full_isolation": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
}


def prediction_errors(observed, predicted):
    """Return MSE, MAE and RMSE between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(len(obs), len(pred))
    if n == 0:
        raise ValueError("cannot compute errors on empty series")
    diff = pred[:n] - obs[:n]
    mse = float(np.mean(diff ** 2))
    return {"MSE": mse, "MAE": float(np.mean(np.abs(diff))), "RMSE": math.sqrt(mse)}


def r_squared(observed, predicted):
    """Coefficient of determination; NaN when the observed series is constant."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(len(obs), len(pred))
    ss_res = float(np.sum((obs[:n] - pred[:n]) ** 2))
    ss_tot = float(np.sum((obs[:n] - np.mean(obs[:n])) ** 2))
    if ss_tot == 0:
        return float("nan")
    return 1.0 - ss_res / ss_tot


def compare_models(observed, predictions, path):
    """Compare prediction accuracy of several models and write a text report.

    Args:
        observed: observed active infectious series.
        predictions: dict model_name -> predicted series.
        path: output text file.
    Returns the list of result rows sorted by MSE.
    """
    rows = []
    for name, pred in predictions.items():
        err = prediction_errors(observed, pred)
        rows.append({"model": name, **err, "R2": r_squared(observed, pred)})
    rows.sort(key=lambda r: r["MSE"])
    lines = ["Model prediction accuracy (active infectious cases I)", ""]
    lines.append(f"{'model':<20}{'MSE':>16}{'MAE':>16}{'RMSE':>16}{'R2':>10}")
    for row in rows:
        lines.append(f"{row['model']:<20}{row['MSE']:>16.4f}{row['MAE']:>16.4f}"
                     f"{row['RMSE']:>16.4f}{row['R2']:>10.4f}")
    if rows:
        lines.append("")
        lines.append(f"Best model (lowest MSE): {rows[0]['model']}")
    write_text(path, lines)
    return rows


def _epidemic_metrics(result, population):
    infectious = np.asarray(result["I"], dtype=float)
    idx = int(np.argmax(infectious))
    return {
        "peak_I": float(infectious[idx]),
        "peak_day": int(result["time"][idx]),
        "final_size": float(result["R"][-1]) / population,
    }


def run_sensitivity_analysis(base_config, csv_path, summary_path,
                             factors=(0.8, 1.0, 1.2)):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter in SENSITIVITY_PARAMETERS is scaled by each factor. Outputs
    peak infection, peak day, final epidemic size and R0 to a CSV file, and
    relative elasticities (of peak_I and final_size) to a summary file.
    """
    base_model = SEIRModel(base_config)
    base_cfg = base_model.config
    base_metrics = _epidemic_metrics(base_model.run_simulation(), base_model.N)
    rows = []
    metrics_by_key = {}
    for param in SENSITIVITY_PARAMETERS:
        for factor in factors:
            cfg = dict(base_cfg)
            cfg[param] = base_cfg[param] * factor
            model = SEIRModel(cfg)
            res = model.run_simulation()
            metrics = _epidemic_metrics(res, model.N)
            metrics_by_key[(param, factor)] = metrics
            rows.append({
                "parameter": param,
                "factor": factor,
                "value": cfg[param],
                **metrics,
                "R0_basic": res["R0_basic"],
            })
    df = pd.DataFrame(rows)
    save_csv(df, csv_path)

    lo, hi = min(factors), max(factors)
    lines = ["SEIR sensitivity analysis (one-at-a-time, factors "
             f"{list(factors)})", ""]
    lines.append(f"Base case: peak_I={base_metrics['peak_I']:.2f}, "
                 f"peak_day={base_metrics['peak_day']}, "
                 f"final_size={base_metrics['final_size']:.4f}")
    lines.append("")
    lines.append("Elasticity = (relative change of output) / (relative change of parameter)")
    lines.append(f"{'parameter':<10}{'elasticity(peak_I)':>22}{'elasticity(final_size)':>26}")
    for param in SENSITIVITY_PARAMETERS:
        m_lo = metrics_by_key[(param, lo)]
        m_hi = metrics_by_key[(param, hi)]
        elasticities = []
        for key in ("peak_I", "final_size"):
            base_val = base_metrics[key]
            if base_val == 0 or hi == lo:
                elasticities.append(float("nan"))
                continue
            rel_out = (m_hi[key] - m_lo[key]) / base_val
            rel_in = (hi - lo)
            elasticities.append(rel_out / rel_in)
        lines.append(f"{param:<10}{elasticities[0]:>22.4f}{elasticities[1]:>26.4f}")
    lines.append("")
    most = max(SENSITIVITY_PARAMETERS,
               key=lambda p: abs(np.nan_to_num(
                   (metrics_by_key[(p, hi)]["peak_I"] - metrics_by_key[(p, lo)]["peak_I"]))))
    lines.append(f"Most influential parameter on peak infection: {most}")
    write_text(summary_path, lines)
    return df


def latent_period_comparison(base_config, infectious_factor, path):
    """Compare SEIR models without and with infectiousness during incubation.

    Model A: exposed individuals are not infectious (latent_infectiousness = 0).
    Model B: exposed individuals are infectious with relative factor
    `infectious_factor` (latent_infectiousness = infectious_factor).
    """
    scenarios = [("no_latent_infectiousness", 0.0),
                 ("latent_infectiousness", float(infectious_factor))]
    lines = ["Latent-period (incubation) infectiousness comparison (SEIR)", ""]
    outcomes = {}
    for label, factor in scenarios:
        cfg = dict(base_config or {})
        cfg["latent_infectiousness"] = factor
        model = SEIRModel(cfg)
        res = model.run_simulation()
        metrics = _epidemic_metrics(res, model.N)
        total_infected = float(res["R"][-1] + res["I"][-1] + res["E"][-1])
        outcomes[label] = {**metrics, "total_infected": total_infected}
        lines.append(f"[{label}] latent infectiousness factor = {factor}")
        lines.append(f"  peak infectious I = {metrics['peak_I']:.2f}")
        lines.append(f"  peak day = {metrics['peak_day']}")
        lines.append(f"  final recovered R = {res['R'][-1]:.2f}")
        lines.append(f"  total ever infected (E+I+R at end) = {total_infected:.2f}")
        lines.append("")
    diff = (outcomes["latent_infectiousness"]["peak_I"]
            - outcomes["no_latent_infectiousness"]["peak_I"])
    lines.append(f"Peak infectious difference (with - without) = {diff:.2f}")
    write_text(path, lines)
    return outcomes


def run_spatial_strategies(base_config, seed, path=None):
    """Run the spatial model under each isolation strategy.

    Returns (results, metrics): results maps strategy name to the model output
    (including snapshots); metrics summarizes peak infection and final total
    infections, and the reduction relative to no isolation.
    """
    results = {}
    metrics = {}
    for name, overrides in SPATIAL_STRATEGIES.items():
        cfg = dict(base_config or {})
        cfg.update(overrides)
        cfg["seed"] = seed
        model = SpatialBrownianModel(cfg)
        res = model.run_simulation()
        infected_total = res["E"] + res["I"] + res["R"]
        peak_idx = int(np.argmax(res["I"]))
        metrics[name] = {
            "peak_I": int(res["I"].max()),
            "peak_day": peak_idx,
            "final_infected_total": int(infected_total[-1]),
            "max_isolated": int(res["isolated"].max()),
        }
        results[name] = res
        logger.info("spatial strategy %s: final infected total %d",
                    name, metrics[name]["final_infected_total"])
    base_total = metrics["no_isolation"]["final_infected_total"]
    for name in metrics:
        final = metrics[name]["final_infected_total"]
        metrics[name]["reduction_vs_no_isolation"] = (
            1.0 - final / base_total if base_total > 0 else 0.0)
    if path:
        lines = ["Spatial Brownian model: isolation strategy comparison", ""]
        for name, m in metrics.items():
            lines.append(f"[{name}]")
            lines.append(f"  peak infectious = {m['peak_I']}")
            lines.append(f"  peak day = {m['peak_day']}")
            lines.append(f"  final total infected = {m['final_infected_total']}")
            lines.append(f"  max simultaneously isolated = {m['max_isolated']}")
            lines.append(f"  reduction vs no isolation = {m['reduction_vs_no_isolation']:.4f}")
            lines.append("")
        write_text(path, lines)
    return results, metrics
