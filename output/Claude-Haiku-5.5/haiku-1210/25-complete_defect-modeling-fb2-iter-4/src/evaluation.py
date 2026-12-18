"""Model evaluation: prediction errors, sensitivity, latent-period and
spatial isolation-strategy comparisons."""

import logging

import numpy as np
import pandas as pd
from dataclasses import dataclass

from io_utils import write_lines
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel, set_random_seed
from parameter_estimation import simulate_seir, simulate_sir, simulate_si

logger = logging.getLogger(__name__)

SENSITIVE_PARAMETERS = ("beta", "sigma", "gamma")
MODEL_NAMES = ("SI", "SIR", "SEIR")


@dataclass
class PredictionError:
    """Mean squared error and mean absolute error of a prediction."""

    mse: float
    mae: float


def compute_prediction_error(observed, predicted):
    """Compute MSE and MAE between observed and predicted arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted must have the same non-zero shape")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("observed and predicted must be finite")
    diff = pred - obs
    return PredictionError(mse=float(np.mean(diff ** 2)),
                           mae=float(np.mean(np.abs(diff))))


def _seir_metrics(config):
    """Peak infectious count, its day and the final attack fraction."""
    model = SEIRModel(config)
    out = model.run_simulation()
    peak = float(np.max(out["I"]))
    peak_day = int(np.argmax(out["I"]))
    final_fraction = float(out["R"][-1] / model.N)
    return peak, peak_day, final_fraction


def _influence_label(elasticity):
    magnitude = abs(elasticity)
    if magnitude > 1.0:
        return "high"
    if magnitude > 0.1:
        return "moderate"
    return "low"


def run_sensitivity_analysis(seir_config, perturbation_percent,
                             csv_path, summary_path):
    """One-at-a-time sensitivity of the SEIR peak to beta, sigma and gamma.

    Each parameter is perturbed by +/- perturbation_percent. The elasticity
    of the peak infectious count is (dPeak/Peak) / (dParam/Param) using a
    central difference. Returns the results as a DataFrame.
    """
    if not 0 < perturbation_percent < 100:
        raise ValueError("perturbation_percent must lie in (0, 100)")
    p = perturbation_percent / 100.0
    base_peak, _, _ = _seir_metrics(seir_config)
    rows = []
    summary = ["SENSITIVITY ANALYSIS SUMMARY",
               f"Perturbation: +/-{perturbation_percent}%",
               "Output metric: peak infectious count of the SEIR model", ""]
    for name in SENSITIVE_PARAMETERS:
        base_value = float(seir_config[name])
        peaks = {}
        for case, factor in (("minus", 1.0 - p), ("base", 1.0), ("plus", 1.0 + p)):
            cfg = dict(seir_config)
            cfg[name] = base_value * factor
            peak, peak_day, final = _seir_metrics(cfg)
            peaks[case] = peak
            rows.append({
                "parameter": name,
                "case": case,
                "parameter_value": base_value * factor,
                "peak_infectious": peak,
                "peak_day": peak_day,
                "final_size_fraction": final,
                "relative_change_peak_pct": 100.0 * (peak - base_peak) / base_peak,
                "elasticity_peak": np.nan,
            })
        elasticity = (peaks["plus"] - peaks["minus"]) / (base_peak * 2.0 * p)
        rows[-2]["elasticity_peak"] = elasticity
        summary.append(f"{name}: elasticity of peak = {elasticity:+.4f} "
                       f"({_influence_label(elasticity)} influence)")
    table = pd.DataFrame(rows)
    csv_dir_df = table.copy()
    csv_dir_df.to_csv(csv_path, index=False, float_format="%.6f")
    write_lines(summary_path, summary)
    return table


def compare_latent_period(seir_config, path):
    """Compare SEIR runs without and with infectiousness in the latent period."""
    results = {}
    for label, flag in (("without_latent_infectiousness", False),
                        ("with_latent_infectiousness", True)):
        cfg = dict(seir_config, latent_infectious=flag)
        model = SEIRModel(cfg)
        out = model.run_simulation()
        results[label] = {
            "peak_infectious": float(np.max(out["I"])),
            "peak_day": int(np.argmax(out["I"])),
            "max_exposed": float(np.max(out["E"])),
            "final_size_fraction": float(1.0 - out["S"][-1] / model.N),
        }
    without = results["without_latent_infectiousness"]
    with_latent = results["with_latent_infectiousness"]
    lines = ["LATENT PERIOD INFECTIOUSNESS COMPARISON", "=" * 60]
    for label, metrics in results.items():
        lines.append(label)
        for key, value in metrics.items():
            lines.append(f"  {key}: {value:.4f}" if isinstance(value, float)
                         else f"  {key}: {value}")
    lines += [
        "",
        "Differences (with - without):",
        f"  peak_infectious: {with_latent['peak_infectious'] - without['peak_infectious']:+.4f}",
        f"  peak_day: {with_latent['peak_day'] - without['peak_day']:+d}",
        f"  final_size_fraction: {with_latent['final_size_fraction'] - without['final_size_fraction']:+.6f}",
    ]
    write_lines(path, lines)
    return results


def compare_models(observed_I, observed_R, population, estimator,
                   train_fraction, contact_rate, path):
    """Fit SI, SIR and SEIR on the training part of the data and compare
    cumulative-infection predictions in-sample and out-of-sample.

    Cumulative infections are I + R for the SIR and SEIR models and the
    cumulative I for the SI model.
    """
    obs_i = np.asarray(observed_I, dtype=float)
    obs_r = np.asarray(observed_R, dtype=float)
    n = obs_i.size
    train_n = int(n * train_fraction)
    if not 4 <= train_n < n:
        raise ValueError("train_fraction leaves too few observations")
    cumulative = obs_i + obs_r
    population = float(population)

    fits = {}
    si_fit = estimator.fit_si(cumulative[:train_n], population, contact_rate)
    fits["SI"] = (si_fit, simulate_si(si_fit.parameters(), population,
                                      contact_rate, cumulative[0], n - 1))
    sir_fit = estimator.fit_sir(obs_i[:train_n], obs_r[:train_n], population)
    pred_i, pred_r = simulate_sir(sir_fit.parameters(), population,
                                  obs_i[0], obs_r[0], n - 1)
    fits["SIR"] = (sir_fit, pred_i + pred_r)
    seir_fit = estimator.fit_seir(obs_i[:train_n], obs_r[:train_n], population)
    pred_i, pred_r = simulate_seir(seir_fit.parameters(), population,
                                   obs_i[0], obs_r[0], n - 1)
    fits["SEIR"] = (seir_fit, pred_i + pred_r)

    summary = {}
    lines = ["MODEL COMPARISON (cumulative infections = I + R)", "=" * 60,
             f"Total days: {n}; training days: {train_n}; "
             f"test days: {n - train_n}", ""]
    for name in MODEL_NAMES:
        fit, pred = fits[name]
        in_err = compute_prediction_error(cumulative[:train_n], pred[:train_n])
        out_err = compute_prediction_error(cumulative[train_n:], pred[train_n:])
        summary[name] = {
            "parameters": fit.parameters(),
            "fit_rmse": fit.rmse,
            "in_sample": in_err,
            "out_of_sample": out_err,
        }
        lines += [
            f"Model: {name}",
            f"  parameters: " + ", ".join(f"{k}={v:.6g}"
                                         for k, v in fit.parameters().items()),
            f"  in-sample MSE={in_err.mse:.4f} MAE={in_err.mae:.4f}",
            f"  out-of-sample MSE={out_err.mse:.4f} MAE={out_err.mae:.4f}",
            "",
        ]
    best = min(MODEL_NAMES, key=lambda m: summary[m]["out_of_sample"].mse)
    lines.append(f"Best out-of-sample model (lowest MSE): {best}")
    write_lines(path, lines)
    return {"models": summary, "best_model": best,
            "train_days": train_n, "total_days": n}


def compare_spatial_strategies(spatial_config, strategies, seed, path):
    """Run the spatial model under each isolation strategy with the same seed.

    Returns a dict: strategy name -> {"result", "total_infected",
    "peak_infectious", "peak_day", "peak_isolated", "reduction_pct"}.
    The reduction is relative to the first strategy in the list.
    """
    results = {}
    for strategy in strategies:
        cfg = dict(spatial_config)
        cfg.update(strategy.to_config())
        set_random_seed(seed)
        model = SpatialBrownianModel(cfg)
        out = model.run_simulation()
        total_infected = float(model.num_individuals - out["S"][-1])
        results[strategy.name] = {
            "result": out,
            "total_infected": total_infected,
            "peak_infectious": int(np.max(out["I"])),
            "peak_day": int(np.argmax(out["I"])),
            "peak_isolated": int(np.max(out["isolated"])),
            "reduction_pct": 0.0,
        }
    baseline_name = strategies[0].name
    baseline = results[baseline_name]["total_infected"]
    lines = ["SPATIAL ISOLATION STRATEGY COMPARISON", "=" * 60]
    for name, entry in results.items():
        if baseline > 0:
            entry["reduction_pct"] = 100.0 * (baseline - entry["total_infected"]) / baseline
        lines.append(
            f"{name}: total infected={entry['total_infected']:.0f}, "
            f"peak infectious={entry['peak_infectious']} "
            f"(day {entry['peak_day']}), peak isolated={entry['peak_isolated']}, "
            f"reduction vs {baseline_name}={entry['reduction_pct']:.2f}%")
    write_lines(path, lines)
    return results
