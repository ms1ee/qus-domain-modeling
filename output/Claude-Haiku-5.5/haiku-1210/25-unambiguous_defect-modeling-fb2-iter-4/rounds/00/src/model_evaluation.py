"""Model evaluation: prediction errors, parameter sensitivity and latent-period study."""

import csv
import logging
import os
from dataclasses import dataclass

import numpy as np

from models.seir_model import SEIRModel

LOGGER = logging.getLogger("epidemic_project.evaluation")

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "contact_rate")


@dataclass
class PredictionEvaluation:
    """Mean squared error and mean absolute error of a prediction."""

    mse: float
    mae: float


@dataclass
class ModelComparison:
    """Ranking conclusion for one model."""

    name: str
    conclusion: str


@dataclass
class LatentPeriodComparison:
    """Outcome of one latent-period infectiousness scenario."""

    name: str
    infectious_during_incubation: bool


def compute_prediction_errors(observed, predicted):
    """MSE and MAE over the common length, ignoring non-finite pairs."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(obs.size, pred.size)
    if n == 0:
        raise ValueError("empty series cannot be evaluated")
    obs, pred = obs[:n], pred[:n]
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        raise ValueError("no finite pairs to evaluate")
    diff = pred[mask] - obs[mask]
    return PredictionEvaluation(mse=float(np.mean(diff ** 2)),
                                mae=float(np.mean(np.abs(diff))))


def compare_models(observed, predictions, path):
    """Evaluate several predictions against observations and write a comparison file.

    Parameters
    ----------
    predictions : dict
        Model name -> predicted series.

    Returns
    -------
    list of (ModelComparison, PredictionEvaluation)
        Sorted from best to worst by MSE.
    """
    evaluations = {name: compute_prediction_errors(observed, pred)
                   for name, pred in predictions.items()}
    ranked = sorted(evaluations.items(), key=lambda item: item[1].mse)
    rows = []
    for rank, (name, evaluation) in enumerate(ranked, start=1):
        if rank == 1:
            conclusion = "best prediction accuracy among the compared models"
        else:
            factor = evaluation.mse / ranked[0][1].mse if ranked[0][1].mse > 0 else float("inf")
            conclusion = f"MSE is {factor:.2f} times the best model's MSE"
        rows.append((ModelComparison(name, conclusion), evaluation))
    lines = ["Model prediction comparison (predicted vs observed active infected counts)",
             "", f"{'rank':<6}{'model':<24}{'MSE':>18}{'MAE':>18}  conclusion"]
    for rank, (comparison, evaluation) in enumerate(rows, start=1):
        lines.append(f"{rank:<6}{comparison.name:<24}{evaluation.mse:>18.4f}"
                     f"{evaluation.mae:>18.4f}  {comparison.conclusion}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return rows


def _seir_metrics(config):
    """Peak infected, its day and the final removed count of an SEIR run."""
    result = SEIRModel(config).run_simulation()
    infected = result["I"]
    peak_index = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_index]),
        "peak_day": float(result["time"][peak_index]),
        "final_recovered": float(result["R"][-1]),
    }


def sensitivity_analysis(base_config, perturbations, csv_path, summary_path):
    """One-at-a-time sensitivity of the SEIR outputs to each parameter.

    Writes the full table to ``csv_path`` and a sensitivity index summary to
    ``summary_path``. The index is (relative change of output) / (relative
    change of parameter) from a central difference of +/-10 %.
    """
    base = dict(base_config)
    base_metrics = _seir_metrics(base)
    rows = []
    for param in SENSITIVITY_PARAMETERS:
        p0 = float(base[param])
        for pct in [0.0] + list(perturbations):
            value = p0 * (1.0 + pct / 100.0)
            if pct == 0.0:
                metrics = base_metrics
            else:
                metrics = _seir_metrics(dict(base, **{param: value}))
            rows.append({"parameter": param, "perturbation_percent": pct,
                         "parameter_value": value, **metrics})
    os.makedirs(os.path.dirname(csv_path), exist_ok=True)
    with open(csv_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=[
            "parameter", "perturbation_percent", "parameter_value",
            "peak_infected", "peak_day", "final_recovered"])
        writer.writeheader()
        writer.writerows(rows)

    indices = {}
    for param in SENSITIVITY_PARAMETERS:
        p0 = float(base[param])
        if p0 == 0.0:
            indices[param] = {"peak_infected": float("nan"), "final_recovered": float("nan")}
            continue
        up = _seir_metrics(dict(base, **{param: 1.1 * p0}))
        down = _seir_metrics(dict(base, **{param: 0.9 * p0}))
        indices[param] = {}
        for metric in ("peak_infected", "final_recovered"):
            y0 = base_metrics[metric]
            if y0 == 0.0:
                indices[param][metric] = float("nan")
            else:
                indices[param][metric] = ((up[metric] - down[metric]) / y0) / 0.2
    lines = ["Sensitivity analysis summary (SEIR model)",
             "Index = (relative change of output) / (relative change of parameter),",
             "computed with a central difference of +/-10 %.",
             "", f"Baseline: peak infected={base_metrics['peak_infected']:.2f}, "
                 f"final removed={base_metrics['final_recovered']:.2f}", ""]
    ranked = sorted(SENSITIVITY_PARAMETERS,
                    key=lambda p: -abs(indices[p]["peak_infected"])
                    if np.isfinite(indices[p]["peak_infected"]) else 0.0)
    for param in ranked:
        lines.append(f"{param}: index(peak_infected)={indices[param]['peak_infected']:.4f}, "
                     f"index(final_recovered)={indices[param]['final_recovered']:.4f}")
    lines.append("")
    lines.append("Most influential parameter on the peak: " + ranked[0])
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return rows, indices


def latent_period_comparison(base_config, output_path):
    """Compare SEIR outcomes when exposed individuals are not / are infectious.

    Returns
    -------
    list of (LatentPeriodComparison, dict)
        Scenario descriptors and their outcome metrics.
    """
    scenarios = [
        ("not infectious during incubation", 0.0, False),
        ("partially infectious during incubation (50%)", 0.5, True),
        ("fully infectious during incubation", 1.0, True),
    ]
    results = []
    for name, eps, flag in scenarios:
        metrics = _seir_metrics(dict(base_config, latent_infectiousness=eps))
        results.append((LatentPeriodComparison(name, flag), metrics))
    baseline = results[0][1]["final_recovered"]
    lines = ["Latent-period infectiousness comparison (SEIR model)", ""]
    for descriptor, metrics in results:
        change = (metrics["final_recovered"] - baseline) / baseline * 100.0 if baseline else float("nan")
        lines.append(f"Scenario: {descriptor.name}")
        lines.append(f"  infectious during incubation: {descriptor.infectious_during_incubation}")
        lines.append(f"  peak infected: {metrics['peak_infected']:.2f} on day {metrics['peak_day']:.0f}")
        lines.append(f"  final removed (epidemic size): {metrics['final_recovered']:.2f} "
                     f"({change:+.2f}% vs. no latent infectiousness)")
        lines.append("")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return results
