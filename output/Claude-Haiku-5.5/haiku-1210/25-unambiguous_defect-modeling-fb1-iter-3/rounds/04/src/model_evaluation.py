"""Prediction-error metrics, model comparison, sensitivity and latent-period analyses."""

import math
import os
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from config import DEFAULT_CONFIG
from models.seir_model import SEIRModel
from utils import get_logger, write_lines

logger = get_logger(__name__)

SEIR_METRICS = ("peak_infectious", "peak_day", "final_recovered")


@dataclass
class PredictionError:
    """Mean squared error and mean absolute error of a prediction."""

    mse: float
    mae: float


@dataclass
class SensitivityResult:
    """Relative output change caused by a relative parameter perturbation."""

    parameter_name: str
    perturbation: float
    output_change: float
    metric: str = "peak_infectious"


@dataclass
class ModelComparison:
    """Result of comparing several models; the text report is saved to report_path."""

    report_path: str
    errors: dict = field(default_factory=dict)
    best_model: str = ""


def compute_prediction_error(observed, predicted):
    """Return the MSE and MAE between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    if obs.size == 0:
        raise ValueError("empty series cannot be evaluated")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("non-finite values in prediction error computation")
    diff = pred - obs
    return PredictionError(mse=float(np.mean(diff ** 2)), mae=float(np.mean(np.abs(diff))))


def compare_models(observed, predictions, report_path):
    """Compare models by MSE and MAE.

    observed: {"I": array, "R": array};
    predictions: {model_name: {"I": array, "R": array}} (at least two models).
    Writes the comparison table to ``report_path``.
    """
    if len(predictions) < 2:
        raise ValueError("at least two models are required for a model comparison")
    errors = {}
    for model, targets in predictions.items():
        errors[model] = {}
        for target, pred in targets.items():
            if target in observed:
                errors[model][target] = compute_prediction_error(observed[target], pred)
    best = {}
    for target in ("I", "R"):
        candidates = [(model, errs[target].mse) for model, errs in errors.items()
                      if target in errs]
        if candidates:
            best[target] = min(candidates, key=lambda item: item[1])[0]
    lines = [
        "Model comparison: prediction error against observed Hubei data",
        "(predictions are in-sample fits; persistence = yesterday's value)",
        "",
        f"{'Model':<22}{'Target':<8}{'MSE':>20}{'MAE':>20}",
    ]
    for model, targets in errors.items():
        for target, err in targets.items():
            lines.append(f"{model:<22}{target:<8}{err.mse:>20.4f}{err.mae:>20.4f}")
    lines.append("")
    for target, model in best.items():
        lines.append(f"Lowest MSE for {target}: {model}")
    write_lines(report_path, lines)
    return ModelComparison(report_path=report_path, errors=errors,
                           best_model=best.get("I", ""))


def seir_metrics(result):
    """Peak infectious count, day of the peak and final recovered count."""
    infectious = np.asarray(result["I"], dtype=float)
    peak_index = int(np.argmax(infectious))
    return {
        "peak_infectious": float(infectious[peak_index]),
        "peak_day": float(result["time"][peak_index]),
        "final_recovered": float(result["R"][-1]),
    }


def run_sensitivity_analysis(base_config, parameters, perturbation, csv_path, summary_path):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is perturbed by +/- ``perturbation`` (relative).  Results
    are written to ``csv_path`` and a ranking summary to ``summary_path``.
    Returns a list of SensitivityResult.
    """
    if not 0.0 < perturbation < 1.0:
        raise ValueError("perturbation must lie in (0, 1)")
    cfg = dict(DEFAULT_CONFIG["seir"])
    cfg.update(base_config or {})
    baseline = seir_metrics(SEIRModel(cfg).run_simulation())
    rows, results = [], []
    for name in parameters:
        if name not in cfg:
            logger.warning("sensitivity: unknown parameter %s skipped", name)
            continue
        base_value = float(cfg[name])
        if base_value == 0:
            logger.warning("sensitivity: parameter %s is zero; skipped", name)
            continue
        for sign in (-1.0, 1.0):
            delta = sign * perturbation
            trial = dict(cfg)
            trial[name] = base_value * (1.0 + delta)
            try:
                metrics = seir_metrics(SEIRModel(trial).run_simulation())
            except ValueError as exc:
                logger.warning("sensitivity run for %s failed: %s", name, exc)
                continue
            for metric in SEIR_METRICS:
                base_metric = baseline[metric]
                new_metric = metrics[metric]
                if abs(base_metric) > 1e-12:
                    change = (new_metric - base_metric) / base_metric * 100.0
                    elasticity = change / (delta * 100.0)
                else:
                    change = float("nan")
                    elasticity = float("nan")
                rows.append({
                    "parameter_name": name,
                    "base_parameter_value": base_value,
                    "perturbation": delta,
                    "perturbed_parameter_value": base_value * (1.0 + delta),
                    "metric": metric,
                    "baseline_metric": base_metric,
                    "perturbed_metric": new_metric,
                    "output_change_pct": change,
                    "elasticity": elasticity,
                })
                results.append(SensitivityResult(name, delta, change, metric))
    os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
    frame = pd.DataFrame(rows, columns=[
        "parameter_name", "base_parameter_value", "perturbation",
        "perturbed_parameter_value", "metric", "baseline_metric",
        "perturbed_metric", "output_change_pct", "elasticity"])
    frame.to_csv(csv_path, index=False, float_format="%.6f")
    ranking = rank_parameters(results)
    lines = [
        "Sensitivity analysis of the SEIR model (one-at-a-time, relative perturbation "
        f"+/-{perturbation * 100:.0f}%)",
        f"Baseline peak infectious: {baseline['peak_infectious']:.2f} "
        f"on day {baseline['peak_day']:.0f}; final recovered: {baseline['final_recovered']:.2f}",
        "",
        "Parameters ranked by mean |elasticity| of peak infectious count:",
    ]
    for rank, (name, score) in enumerate(ranking, start=1):
        lines.append(f"  {rank}. {name}: {score:.3f}")
    lines.append("")
    lines.append("Elasticity = relative output change / relative parameter change.")
    write_lines(summary_path, lines)
    return results


def rank_parameters(results, metric="peak_infectious"):
    """Rank parameters by mean absolute elasticity for ``metric``."""
    scores = {}
    for item in results:
        if item.metric != metric or not math.isfinite(item.output_change):
            continue
        elasticity = abs(item.output_change) / abs(item.perturbation * 100.0)
        scores.setdefault(item.parameter_name, []).append(elasticity)
    ranked = [(name, float(np.mean(values))) for name, values in scores.items()]
    return sorted(ranked, key=lambda pair: pair[1], reverse=True)


def run_latent_period_comparison(base_config, levels, output_path):
    """Compare SEIR runs with different infectiousness during the latent period.

    levels: iterable of latent_infectiousness values (0 = not infectious).
    Writes the comparison to ``output_path`` and returns a dict keyed by level.
    """
    cfg = dict(DEFAULT_CONFIG["seir"])
    cfg.update(base_config or {})
    summaries = {}
    for level in levels:
        trial = dict(cfg)
        trial["latent_infectiousness"] = float(level)
        result = SEIRModel(trial).run_simulation()
        metrics = seir_metrics(result)
        metrics["final_susceptible"] = float(result["S"][-1])
        metrics["cumulative_infected"] = float(result["N"] if "N" in result else
                                               cfg["N"]) - metrics["final_susceptible"]
        summaries[float(level)] = metrics
    baseline_key = min(summaries)
    lines = [
        "Latent-period infectiousness comparison (SEIR model)",
        f"Parameters: beta={cfg['beta']}, sigma={cfg['sigma']}, gamma={cfg['gamma']}, "
        f"contact_rate={cfg['contact_rate']}, days={cfg['days']}",
        "",
        f"{'latent_infectiousness':<24}{'peak_I':>12}{'peak_day':>10}"
        f"{'final_R':>12}{'cum_infected':>14}",
    ]
    for level in sorted(summaries):
        m = summaries[level]
        lines.append(f"{level:<24.2f}{m['peak_infectious']:>12.2f}{m['peak_day']:>10.1f}"
                     f"{m['final_recovered']:>12.2f}{m['cumulative_infected']:>14.2f}")
    lines.append("")
    base = summaries[baseline_key]
    for level in sorted(summaries):
        if level == baseline_key:
            continue
        m = summaries[level]
        lines.append(
            f"With latent infectiousness {level:.2f} vs {baseline_key:.2f}: peak infectious "
            f"changes by {m['peak_infectious'] - base['peak_infectious']:+.2f}, "
            f"peak day by {m['peak_day'] - base['peak_day']:+.1f} days, "
            f"cumulative infections by {m['cumulative_infected'] - base['cumulative_infected']:+.2f}.")
    write_lines(output_path, lines)
    return summaries
