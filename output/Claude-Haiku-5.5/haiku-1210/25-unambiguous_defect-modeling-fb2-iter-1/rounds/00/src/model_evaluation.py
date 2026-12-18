"""Prediction error, model comparison, sensitivity and latent-period analyses."""

import csv
import logging
import math
import os
from dataclasses import dataclass

import numpy as np

from models.numerics import require_positive_finite
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from report import write_lines

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = {"SEIR": ["beta", "sigma", "gamma"], "SIR": ["beta", "gamma"]}


@dataclass
class PredictionError:
    """Mean squared error and mean absolute error of a prediction."""

    mse: float
    mae: float


@dataclass
class LatentPeriodComparison:
    """Peak and final-size metrics for one latent-period infectiousness setting."""

    withInfectiousness: bool
    latentInfectivity: float
    r0: float
    peakInfected: float
    peakDay: int
    finalRecovered: float


def prediction_error(observed, predicted):
    """Compute MSE and MAE over the finite pairs of two equal-length series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same shape")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        raise ValueError("no finite pairs available for error computation")
    err = pred[mask] - obs[mask]
    return PredictionError(mse=float(np.mean(err ** 2)), mae=float(np.mean(np.abs(err))))


def persistence_prediction(observed):
    """Naive baseline: tomorrow's value equals today's observed value."""
    obs = np.asarray(observed, dtype=float)
    return np.concatenate([[obs[0]], obs[:-1]])


def compare_models(observed, predictions, path):
    """Compare predictions by MSE and MAE, rank them and write a report."""
    results = {}
    for name, pred in predictions.items():
        try:
            results[name] = prediction_error(observed, pred)
        except ValueError as exc:
            logger.warning("Error computation for %s failed: %s", name, exc)
            results[name] = PredictionError(float("nan"), float("nan"))

    def sort_key(item):
        mse = item[1].mse
        return mse if math.isfinite(mse) else math.inf

    ranked = sorted(results.items(), key=sort_key)
    lines = ["Model comparison: prediction error on active infected cases (I)",
             "=" * 64,
             f"{'Model':<24}{'MSE':>18}{'MAE':>16}{'RMSE':>16}"]
    for name, err in ranked:
        rmse = math.sqrt(err.mse) if math.isfinite(err.mse) else float("nan")
        lines.append(f"{name:<24}{err.mse:>18.4f}{err.mae:>16.4f}{rmse:>16.4f}")
    best = ranked[0][0] if ranked and math.isfinite(ranked[0][1].mse) else "none"
    lines.append("")
    lines.append(f"Best model by MSE: {best}")
    write_lines(path, lines)
    logger.info("Model comparison written to %s", path)
    return results


def _run_epidemic(model_name, config):
    """Run SIR or SEIR and return peak infected, its day and final recovered."""
    if model_name == "SEIR":
        result = SEIRModel(config).run_simulation()
    else:
        result = SIRModel(config).run_simulation()
    infected = result["I"]
    return {
        "peak": float(np.max(infected)),
        "peak_day": int(np.argmax(infected)),
        "final": float(result["R"][-1]),
    }


def run_sensitivity_analysis(seir_config, sir_config, perturbation_percent,
                             csv_path, summary_path):
    """Perturb each parameter by +/- perturbation_percent and record the effects.

    Writes one CSV row per perturbed run and a text summary ranking parameters
    by the central-difference elasticity of the peak infected count.
    Returns {model: [(parameter, elasticity), ...]} sorted by |elasticity|.
    """
    pert = require_positive_finite("perturbation_percent", perturbation_percent)
    if pert >= 100.0:
        raise ValueError("perturbation_percent must be below 100")
    fraction = pert / 100.0
    base_configs = {"SEIR": seir_config, "SIR": sir_config}

    rows = []
    ranking = {}
    summary_lines = ["Sensitivity analysis summary", "=" * 64,
                     f"Perturbation: +/-{pert:.1f}% of each base parameter", ""]
    for model_name, base_cfg in base_configs.items():
        base_out = _run_epidemic(model_name, dict(base_cfg))
        elasticities = []
        for param in SENSITIVITY_PARAMETERS[model_name]:
            base_value = float(base_cfg[param])
            outcomes = {}
            for sign in (-1, 1):
                value = base_value * (1.0 + sign * fraction)
                out = _run_epidemic(model_name, dict(base_cfg, **{param: value}))
                outcomes[sign] = out
                peak_change = (100.0 * (out["peak"] - base_out["peak"]) / base_out["peak"]
                               if base_out["peak"] > 0 else float("nan"))
                final_change = (100.0 * (out["final"] - base_out["final"]) / base_out["final"]
                                if base_out["final"] > 0 else float("nan"))
                rows.append({
                    "model": model_name,
                    "parameter": param,
                    "base_value": base_value,
                    "perturbation_percent": sign * pert,
                    "perturbed_value": value,
                    "peak_infected": out["peak"],
                    "peak_day": out["peak_day"],
                    "final_recovered": out["final"],
                    "peak_change_percent": peak_change,
                    "final_change_percent": final_change,
                })
            if base_out["peak"] > 0 and base_value > 0:
                elasticity = ((outcomes[1]["peak"] - outcomes[-1]["peak"])
                              / base_out["peak"] / (2.0 * fraction))
            else:
                elasticity = float("nan")
            elasticities.append((param, elasticity))
        elasticities.sort(key=lambda item: abs(item[1]) if math.isfinite(item[1]) else -1.0,
                          reverse=True)
        ranking[model_name] = elasticities
        summary_lines.append(f"{model_name} (base peak infected = {base_out['peak']:.2f})")
        for rank, (param, elasticity) in enumerate(elasticities, start=1):
            summary_lines.append(f"  {rank}. {param:<8} elasticity of peak infected = "
                                 f"{elasticity:+.4f}")
        summary_lines.append("")

    os.makedirs(os.path.dirname(csv_path), exist_ok=True)
    fieldnames = ["model", "parameter", "base_value", "perturbation_percent",
                  "perturbed_value", "peak_infected", "peak_day", "final_recovered",
                  "peak_change_percent", "final_change_percent"]
    with open(csv_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    write_lines(summary_path, summary_lines)
    logger.info("Sensitivity analysis written to %s", csv_path)
    return ranking


def run_latent_period_comparison(seir_config, path):
    """Compare SEIR runs without and with infectiousness in the latent period."""
    rows = []
    for with_infectiousness, eps in ((False, 0.0), (True, 1.0)):
        model = SEIRModel(dict(seir_config, latent_infectivity=eps))
        result = model.run_simulation()
        peak_index = int(np.argmax(result["I"]))
        rows.append(LatentPeriodComparison(
            withInfectiousness=with_infectiousness,
            latentInfectivity=eps,
            r0=float(model.basic_reproduction_number),
            peakInfected=float(result["I"][peak_index]),
            peakDay=peak_index,
            finalRecovered=float(result["R"][-1]),
        ))

    without, with_inf = rows[0], rows[1]
    change = (100.0 * (with_inf.peakInfected - without.peakInfected) / without.peakInfected
              if without.peakInfected > 0 else float("nan"))
    lines = ["Latent period comparison (SEIR)", "=" * 64,
             f"{'Setting':<28}{'R0':>10}{'Peak I':>16}{'Peak day':>10}{'Final R':>16}"]
    for row in rows:
        label = "with latent infectiousness" if row.withInfectiousness else "without latent infectiousness"
        lines.append(f"{label:<28}{row.r0:>10.3f}{row.peakInfected:>16.2f}"
                     f"{row.peakDay:>10d}{row.finalRecovered:>16.2f}")
    lines.append("")
    lines.append(f"Change in peak infected when exposed individuals transmit: {change:+.2f}%")
    write_lines(path, lines)
    logger.info("Latent period comparison written to %s", path)
    return rows
