"""Sensitivity analysis, prediction error metrics, latent-period and isolation studies."""

import logging
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from config import write_lines
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS, SEIRModel
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS, SpatialBrownianModel

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
PERTURBATIONS = (-0.2, -0.1, 0.1, 0.2)


@dataclass
class PredictionMetric:
    """Mean squared error and mean absolute error of a prediction."""

    mse: float
    mae: float


@dataclass
class LatentPeriodComparison:
    """Outcome of an SEIR run with or without infectiousness during incubation."""

    withInfectiousness: bool
    peakInfectious: float
    finalSize: float
    peakDay: int = 0
    latentInfectiousness: float = 0.0


def _seir_metrics(config):
    model = SEIRModel(config)
    result = model.run_simulation()
    infectious = result["I"]
    return {
        "peak_infectious": float(infectious.max()),
        "peak_day": int(np.argmax(infectious)),
        "final_size_fraction": float(result["R"][-1] / model.N),
    }


def run_sensitivity_analysis(base_config=None, parameters=SENSITIVITY_PARAMETERS,
                             perturbations=PERTURBATIONS, output_path=None):
    """Perturb each SEIR parameter and record the effect on the outputs.

    Returns a DataFrame with columns ``parameter``, ``perturbation_ratio``,
    ``parameter_value``, ``peak_infectious``, ``peak_day``, ``final_size_fraction``.
    The baseline row has parameter ``"baseline"``. The CSV is written to
    ``output_path`` when given.
    """
    base = dict(SEIR_DEFAULTS)
    base.update(base_config or {})
    rows = []
    baseline_metrics = _seir_metrics(base)
    rows.append({"parameter": "baseline", "perturbation_ratio": 0.0,
                 "parameter_value": float("nan"), **baseline_metrics})
    for parameter in parameters:
        for ratio in perturbations:
            config = dict(base)
            value = float(base[parameter]) * (1.0 + ratio)
            config[parameter] = value
            metrics = _seir_metrics(config)
            rows.append({"parameter": parameter, "perturbation_ratio": ratio,
                         "parameter_value": value, **metrics})
    frame = pd.DataFrame(rows)
    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        frame.to_csv(output_path, index=False)
    return frame


def summarize_sensitivity(frame, output_path=None):
    """Compute central-difference elasticities and write a text summary."""
    base = frame[frame["parameter"] == "baseline"].iloc[0]
    lines = [
        f"Baseline: peak infectious = {base['peak_infectious']:.2f}, "
        f"final size fraction = {base['final_size_fraction']:.4f}",
        "Elasticity = (relative change of output) / (relative change of parameter),",
        "estimated from the +10% and -10% perturbations.",
        "",
    ]
    ranking = []
    for parameter in SENSITIVITY_PARAMETERS:
        subset = frame[frame["parameter"] == parameter]
        up = subset[np.isclose(subset["perturbation_ratio"], 0.1)].iloc[0]
        down = subset[np.isclose(subset["perturbation_ratio"], -0.1)].iloc[0]
        for metric in ("peak_infectious", "final_size_fraction"):
            base_value = float(base[metric])
            if base_value != 0:
                elasticity = (float(up[metric]) - float(down[metric])) / (base_value * 0.2)
            else:
                elasticity = float("nan")
            lines.append(f"  {parameter:>6} -> {metric:<20}: elasticity = {elasticity:+.4f}")
            if metric == "final_size_fraction":
                ranking.append((abs(elasticity) if np.isfinite(elasticity) else -1.0, parameter))
    ranking.sort(reverse=True)
    lines.append("")
    lines.append("Parameters ranked by influence on the final epidemic size:")
    for rank, (_, parameter) in enumerate(ranking, start=1):
        lines.append(f"  {rank}. {parameter}")
    if output_path:
        write_lines(output_path, lines)
    return lines


def evaluate_predictions(observed_infectious, observed_recovered, predictions, output_path=None):
    """Compute MSE and MAE of each model's predictions against observations.

    Parameters
    ----------
    predictions : dict
        Maps model name to a tuple ``(predicted_infectious, predicted_recovered)``.

    Returns
    -------
    dict
        ``{model: {"I": PredictionMetric, "R": PredictionMetric, "combined": PredictionMetric}}``
    """
    observed_i = np.asarray(observed_infectious, dtype=float)
    observed_r = np.asarray(observed_recovered, dtype=float)
    results = {}
    for name, (pred_i, pred_r) in predictions.items():
        pred_i = np.asarray(pred_i, dtype=float)[:observed_i.size]
        pred_r = np.asarray(pred_r, dtype=float)[:observed_r.size]
        metric_i = PredictionMetric(float(np.mean((pred_i - observed_i) ** 2)),
                                    float(np.mean(np.abs(pred_i - observed_i))))
        metric_r = PredictionMetric(float(np.mean((pred_r - observed_r) ** 2)),
                                    float(np.mean(np.abs(pred_r - observed_r))))
        combined = PredictionMetric((metric_i.mse + metric_r.mse) / 2.0,
                                    (metric_i.mae + metric_r.mae) / 2.0)
        results[name] = {"I": metric_i, "R": metric_r, "combined": combined}

    if output_path:
        lines = [
            "Model prediction accuracy comparison",
            "=" * 60,
            f"Observations: {observed_i.size} daily points",
            "Series I = active infected cases, R = cumulative removed cases",
            "Predictions use the fitted parameters and the observed day-0 state.",
            "",
            f"{'Model':<8}{'Series':<10}{'MSE':>18}{'MAE':>18}",
        ]
        for name, metrics in results.items():
            for series in ("I", "R", "combined"):
                metric = metrics[series]
                lines.append(f"{name:<8}{series:<10}{metric.mse:>18.4f}{metric.mae:>18.4f}")
        best = min(results, key=lambda model: results[model]["combined"].mse)
        lines.append("")
        lines.append(f"Best model by combined MSE: {best}")
        write_lines(output_path, lines)
    return results


def latent_period_comparison(base_config=None, infectiousness_levels=(0.0, 0.5), output_path=None):
    """Compare SEIR outcomes with and without infectiousness during incubation."""
    comparisons = []
    for level in infectiousness_levels:
        config = dict(base_config or {})
        config["latent_infectiousness"] = float(level)
        model = SEIRModel(config)
        result = model.run_simulation()
        infectious = result["I"]
        comparisons.append(LatentPeriodComparison(
            withInfectiousness=bool(level > 0),
            peakInfectious=float(infectious.max()),
            finalSize=float(result["R"][-1]),
            peakDay=int(np.argmax(infectious)),
            latentInfectiousness=float(level),
        ))

    if output_path:
        lines = [
            "Latent-period infectiousness comparison",
            "=" * 60,
            "latent_infectiousness = relative infectiousness of exposed people",
            "",
            f"{'latent_inf':>10}{'with_inf':>10}{'peak_I':>14}{'peak_day':>10}{'final_R':>14}",
        ]
        for item in comparisons:
            lines.append(
                f"{item.latentInfectiousness:>10.2f}{str(item.withInfectiousness):>10}"
                f"{item.peakInfectious:>14.2f}{item.peakDay:>10d}{item.finalSize:>14.2f}"
            )
        if len(comparisons) >= 2:
            first, second = comparisons[0], comparisons[-1]
            lines.append("")
            lines.append(
                f"Peak infectious change (with vs without): "
                f"{second.peakInfectious - first.peakInfectious:+.2f}"
            )
            lines.append(
                f"Final size change (with vs without): {second.finalSize - first.finalSize:+.2f}"
            )
        write_lines(output_path, lines)
    return comparisons


def run_spatial_isolation_comparison(base_config=None, runs=3, output_path=None):
    """Compare spatial epidemics with and without isolation, averaged over seeds."""
    base_seed = int((base_config or {}).get("seed", SPATIAL_DEFAULTS["seed"]))
    scenarios = {
        "no_isolation": {"v1": 0.0, "v2": 0.0},
        "with_isolation": {},
    }
    summary = {}
    for name, overrides in scenarios.items():
        peaks = []
        finals = []
        for run_index in range(runs):
            config = dict(base_config or {})
            config.update(overrides)
            config["seed"] = base_seed + run_index
            model = SpatialBrownianModel(config)
            history = model.run_simulation()
            peaks.append(float(history["I"].max()))
            finals.append(float(history["R"][-1] / model.num_individuals))
        summary[name] = {
            "mean_peak_infectious": float(np.mean(peaks)),
            "mean_final_size_fraction": float(np.mean(finals)),
        }

    without = summary["no_isolation"]["mean_peak_infectious"]
    with_iso = summary["with_isolation"]["mean_peak_infectious"]
    inhibition = 1.0 - with_iso / without if without > 0 else float("nan")
    summary["peak_inhibition"] = inhibition

    if output_path:
        lines = [
            "Spatial Brownian model: effect of isolation on transmission",
            "=" * 60,
            f"Runs averaged per scenario: {runs}",
            "",
        ]
        for name in scenarios:
            values = summary[name]
            lines.append(
                f"{name:<15} mean peak infectious = {values['mean_peak_infectious']:.2f}, "
                f"mean final size fraction = {values['mean_final_size_fraction']:.4f}"
            )
        lines.append("")
        lines.append(f"Relative inhibition of the peak by isolation: {inhibition:.2%}")
        write_lines(output_path, lines)
    return summary
