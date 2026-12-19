"""Model comparison, prediction error, sensitivity, latent-period and spatial isolation analysis."""

import logging
import math
import os

import numpy as np
import pandas as pd

import parameter_estimation as pe
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from utils import write_text

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


def evaluate_predictions(observed, predicted):
    """Return MSE, RMSE, MAE and mean bias between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(obs.size, pred.size)
    obs, pred = obs[:n], pred[:n]
    err = obs - pred
    mse = float(np.mean(err ** 2))
    return {
        "MSE": mse,
        "RMSE": math.sqrt(mse),
        "MAE": float(np.mean(np.abs(err))),
        "bias": float(np.mean(-err)),
    }


def model_predictions(fits, arrays, N):
    """Predict the observed active-infection series with each fitted model."""
    I = np.asarray(arrays["I"], dtype=float)
    R = np.asarray(arrays["R"], dtype=float)
    E = np.asarray(arrays["E"], dtype=float)
    t = np.arange(len(I), dtype=float)
    predictions = {}
    fit = fits.get("SI")
    if fit:
        predictions["SI"] = pe.predict_si(fit["values"]["beta_times_r"], N, max(I[0], 1.0), t)[:, 0]
    fit = fits.get("SIR")
    if fit:
        predictions["SIR"] = pe.predict_sir(
            fit["values"]["beta"], fit["values"]["gamma"], N,
            max(I[0], 1.0), max(R[0], 0.0), t,
        )[:, 0]
    fit = fits.get("SEIR")
    if fit:
        predictions["SEIR"] = pe.predict_seir(
            fit["values"]["beta_times_r"], fit["values"]["sigma"], fit["values"]["gamma"],
            N, max(E[0], 0.0), max(I[0], 1.0), max(R[0], 0.0), t,
        )[:, 0]
    return predictions


def compare_models(arrays, N, fits, path):
    """Compare fitted models by MSE and MAE on the observed I series.

    Writes results to ``path`` and returns a dictionary with per-model metrics
    and the name of the best model (lowest MSE).
    """
    predictions = model_predictions(fits, arrays, N)
    observed = np.asarray(arrays["I"], dtype=float)
    metrics = {name: evaluate_predictions(observed, pred) for name, pred in predictions.items()}
    best = min(metrics, key=lambda name: metrics[name]["MSE"]) if metrics else None
    lines = ["Model prediction comparison (active infected cases I)", "=" * 56, ""]
    for name, m in metrics.items():
        lines.append(
            f"{name}: MSE={m['MSE']:.4e}  RMSE={m['RMSE']:.4e}  "
            f"MAE={m['MAE']:.4e}  bias={m['bias']:.4e}"
        )
    lines.append("")
    lines.append(f"Best model by MSE: {best}" if best else "No model predictions available.")
    write_text(path, "\n".join(lines) + "\n")
    logger.info("Model comparison written to %s", path)
    return {"metrics": metrics, "best": best}


def seir_metrics(result, N):
    """Summary statistics of an SEIR trajectory."""
    I = np.asarray(result["I"], dtype=float)
    peak_idx = int(np.argmax(I))
    return {
        "peak_infected": float(I[peak_idx]),
        "peak_day": float(result["time"][peak_idx]),
        "total_infected": float(N - result["S"][-1]),
        "final_recovered": float(result["R"][-1]),
        "R0_basic": float(result.get("R0_basic", math.nan)),
    }


def run_sensitivity_analysis(base_config, factors, csv_path, summary_path):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each of beta, sigma, gamma and r is multiplied by each factor. Writes a
    CSV table and a summary with log-log elasticities of the peak infection
    count to the given paths. Returns the results DataFrame.
    """
    base_model = SEIRModel(base_config)
    base_values = {
        "beta": base_model.beta,
        "sigma": base_model.sigma,
        "gamma": base_model.gamma,
        "r": base_model.contact_rate,
    }
    rows = []
    for name in SENSITIVITY_PARAMETERS:
        for factor in factors:
            factor = float(factor)
            if factor <= 0:
                logger.warning("Skipping non-positive sensitivity factor %s", factor)
                continue
            cfg = dict(base_config)
            value = base_values[name] * factor
            cfg[name] = value
            try:
                model = SEIRModel(cfg)
                result = model.run_simulation()
            except ValueError as exc:
                logger.warning("Sensitivity run %s x %.2f rejected: %s", name, factor, exc)
                continue
            m = seir_metrics(result, model.N)
            rows.append(
                {
                    "parameter": name,
                    "factor": factor,
                    "value": value,
                    "peak_infected": m["peak_infected"],
                    "peak_day": m["peak_day"],
                    "total_infected": m["total_infected"],
                    "final_recovered": m["final_recovered"],
                    "R0_basic": m["R0_basic"],
                }
            )
    df = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
    df.to_csv(csv_path, index=False, float_format="%.6g")

    elasticities = {}
    lines = ["Sensitivity analysis summary (SEIR, peak infected count)", "=" * 56, ""]
    for name in SENSITIVITY_PARAMETERS:
        sub = df[df["parameter"] == name].sort_values("factor")
        if len(sub) < 2:
            continue
        lo, hi = sub.iloc[0], sub.iloc[-1]
        if lo["peak_infected"] > 0 and hi["peak_infected"] > 0:
            elasticity = (math.log(hi["peak_infected"]) - math.log(lo["peak_infected"])) / (
                math.log(hi["factor"]) - math.log(lo["factor"])
            )
        else:
            elasticity = math.nan
        elasticities[name] = elasticity
        lines.append(
            f"{name}: elasticity of peak infected = {elasticity:.4f} "
            f"(factor {lo['factor']:.2f} -> {hi['factor']:.2f}, "
            f"peak {lo['peak_infected']:.1f} -> {hi['peak_infected']:.1f})"
        )
    ranked = sorted(
        [k for k, v in elasticities.items() if math.isfinite(v)],
        key=lambda k: abs(elasticities[k]),
        reverse=True,
    )
    lines.append("")
    lines.append("Ranking by absolute elasticity: " + (", ".join(ranked) if ranked else "n/a"))
    write_text(summary_path, "\n".join(lines) + "\n")
    logger.info("Sensitivity analysis written to %s and %s", csv_path, summary_path)
    return {"table": df, "elasticities": elasticities, "ranking": ranked}


def latent_period_comparison(base_config, alternative, path):
    """Compare SEIR runs with and without infectiousness during the incubation period."""
    scenarios = {
        "exposed_not_infectious": 0.0,
        "exposed_infectious": float(alternative),
    }
    results = {}
    for name, eps in scenarios.items():
        cfg = dict(base_config, latent_infectivity=eps)
        model = SEIRModel(cfg)
        result = model.run_simulation()
        results[name] = seir_metrics(result, model.N)
        results[name]["latent_infectivity"] = eps
    a = results["exposed_not_infectious"]
    b = results["exposed_infectious"]
    lines = ["Latent (incubation) period infectiousness comparison", "=" * 56, ""]
    for name, m in results.items():
        lines.append(
            f"{name} (eps={m['latent_infectivity']:.2f}): peak infected={m['peak_infected']:.1f} "
            f"at day {m['peak_day']:.0f}; total infected={m['total_infected']:.1f}; "
            f"final recovered={m['final_recovered']:.1f}"
        )
    lines.append("")
    lines.append(
        f"Difference in total infected (infectious - not infectious): "
        f"{b['total_infected'] - a['total_infected']:.1f}"
    )
    lines.append(
        f"Difference in peak infected: {b['peak_infected'] - a['peak_infected']:.1f}"
    )
    write_text(path, "\n".join(lines) + "\n")
    logger.info("Latent period comparison written to %s", path)
    return results


def spatial_isolation_effect(base_config, seeds=3):
    """Compare spatial spread with and without isolation over several random seeds."""
    no_isolation = dict(base_config, v1=0.0, v2=0.0)
    collected = {"isolation": [], "no_isolation": []}
    for seed in range(int(seeds)):
        for label, cfg in (("isolation", base_config), ("no_isolation", no_isolation)):
            model = SpatialBrownianModel(dict(cfg, seed=seed))
            result = model.run_simulation()
            total = model.num_individuals - result["S"][-1]
            collected[label].append((float(result["I"].max()), float(total)))
    summary = {}
    for label, values in collected.items():
        arr = np.asarray(values, dtype=float)
        summary[label] = {
            "mean_peak_infected": float(arr[:, 0].mean()),
            "mean_total_infected": float(arr[:, 1].mean()),
        }
    no_total = summary["no_isolation"]["mean_total_infected"]
    iso_total = summary["isolation"]["mean_total_infected"]
    summary["reduction_percent"] = (
        100.0 * (1.0 - iso_total / no_total) if no_total > 0 else math.nan
    )
    summary["seeds"] = int(seeds)
    return summary
