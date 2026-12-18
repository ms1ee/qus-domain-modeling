"""Model evaluation: prediction errors, sensitivity, latent-period and isolation-strategy studies."""

import logging
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.spatial_brownian_model import STANDARD_STRATEGIES, SpatialBrownianModel

logger = logging.getLogger(__name__)


@dataclass
class ModelEvaluation:
    """Prediction error of one model."""

    model_name: str
    mse: float
    mae: float


def _align(y_true, y_pred):
    a = np.asarray(y_true, dtype=float)
    b = np.asarray(y_pred, dtype=float)
    n = min(len(a), len(b))
    if n == 0:
        raise ValueError("cannot evaluate empty series")
    return a[:n], b[:n]


def mean_squared_error(y_true, y_pred):
    """Mean squared error over the common length of both series."""
    a, b = _align(y_true, y_pred)
    return float(np.mean((a - b) ** 2))


def mean_absolute_error(y_true, y_pred):
    """Mean absolute error over the common length of both series."""
    a, b = _align(y_true, y_pred)
    return float(np.mean(np.abs(a - b)))


def _ensure_parent(path):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)


def compare_predictions(observed, predictions, output_path):
    """Compare model predictions of active infections with observations (MSE and MAE).

    predictions: dict {model_name: predicted series}. Writes output_path and returns
    a list of ModelEvaluation sorted by MSE (best first).
    """
    evaluations = [
        ModelEvaluation(name, mean_squared_error(observed, pred), mean_absolute_error(observed, pred))
        for name, pred in predictions.items()
    ]
    evaluations.sort(key=lambda ev: ev.mse)
    lines = ["Model comparison: prediction of active infectious cases I", "=" * 56, ""]
    lines.append(f"{'model':<12}{'MSE':>22}{'MAE':>18}")
    for ev in evaluations:
        lines.append(f"{ev.model_name:<12}{ev.mse:>22.4f}{ev.mae:>18.4f}")
    if evaluations:
        lines.append("")
        lines.append(f"Best model by MSE: {evaluations[0].model_name}")
    _ensure_parent(output_path)
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return evaluations


def seir_metrics(config):
    """Run an SEIR simulation and return summary metrics."""
    model = SEIRModel(config)
    result = model.run_simulation()
    peak_index = int(np.argmax(result["I"]))
    return {
        "R0": model.R0_basic,
        "peak_infected": float(result["I"][peak_index]),
        "peak_day": peak_index,
        "attack_rate": float((model.N - result["S"][-1]) / model.N),
    }


def sensitivity_analysis(
    base_config,
    output_csv,
    summary_path,
    parameters=("beta", "r", "sigma", "gamma"),
    variations=(-0.2, -0.1, 0.1, 0.2),
):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is multiplied by (1 + v) for every variation v. Writes a CSV with one row
    per run and a summary of normalised sensitivities (elasticities) from the +/-10% pair.
    """
    base = seir_metrics(base_config)
    rows = [{"parameter": "baseline", "variation_percent": 0.0, "value": np.nan, **base}]
    table = {}
    for name in parameters:
        if name not in base_config:
            raise ValueError(f"parameter {name!r} missing from base configuration")
        for variation in variations:
            cfg = dict(base_config)
            cfg[name] = float(base_config[name]) * (1.0 + variation)
            metrics = seir_metrics(cfg)
            table[(name, round(variation, 4))] = metrics
            rows.append(
                {
                    "parameter": name,
                    "variation_percent": round(variation * 100.0, 4),
                    "value": cfg[name],
                    **metrics,
                }
            )
    frame = pd.DataFrame(rows)
    _ensure_parent(output_csv)
    frame.to_csv(output_csv, index=False)

    lines = ["Sensitivity analysis summary (SEIR model)", "=" * 44, ""]
    lines.append(f"Baseline: R0={base['R0']:.4f}, peak I={base['peak_infected']:.2f} "
                 f"at day {base['peak_day']}, attack rate={base['attack_rate']:.4f}")
    lines.append("")
    lines.append("Elasticity = (relative change of output) / (relative change of parameter),")
    lines.append("estimated from the +10% and -10% runs.")
    for name in parameters:
        hi = table.get((name, 0.1))
        lo = table.get((name, -0.1))
        if hi is None or lo is None:
            continue
        line = f"  {name:<8}"
        for key in ("R0", "peak_infected", "attack_rate"):
            base_value = base[key]
            if base_value == 0:
                elasticity = float("nan")
            else:
                elasticity = ((hi[key] - lo[key]) / base_value) / 0.2
            line += f"  {key}={elasticity:+.3f}"
        lines.append(line)
    lines.append("")
    lines.append("Full results: " + os.path.basename(output_csv))
    _ensure_parent(summary_path)
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return frame


def latent_period_comparison(base_config, output_path):
    """Compare SEIR models with and without infectiousness during the incubation period."""
    cfg_without = dict(base_config, includes_latent_infectiousness=False)
    cfg_with = dict(base_config, includes_latent_infectiousness=True)
    res_without = SEIRModel(cfg_without).run_simulation()
    res_with = SEIRModel(cfg_with).run_simulation()
    peak_without = float(np.max(res_without["I"]))
    peak_with = float(np.max(res_with["I"]))
    day_without = int(np.argmax(res_without["I"]))
    day_with = int(np.argmax(res_with["I"]))
    attack_without = float((cfg_without["N"] - res_without["S"][-1]) / cfg_without["N"])
    attack_with = float((cfg_with["N"] - res_with["S"][-1]) / cfg_with["N"])
    lines = [
        "Latent-period infectiousness comparison (SEIR model)",
        "=" * 52,
        "",
        f"latent_factor = {float(cfg_with.get('latent_factor', 0.5)):.3f}",
        f"peak infected without latent infectiousness: {peak_without:.2f} (day {day_without})",
        f"peak infected with latent infectiousness:    {peak_with:.2f} (day {day_with})",
        f"attack rate without: {attack_without:.4f}",
        f"attack rate with:    {attack_with:.4f}",
        f"peak increase: {100.0 * (peak_with - peak_without) / max(peak_without, 1e-12):+.2f}%",
    ]
    _ensure_parent(output_path)
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return {
        "peakInfectedWithLatent": peak_with,
        "peakInfectedWithoutLatent": peak_without,
        "outputFile": output_path,
    }


def compare_isolation_strategies(base_spatial_config, output_path):
    """Run the spatial model under each standard isolation strategy (same random seed).

    Returns {strategy_name: metrics}; writes a text summary including the peak
    inhibition relative to the no-isolation strategy.
    """
    metrics = {}
    for strategy in STANDARD_STRATEGIES:
        cfg = strategy.apply(dict(base_spatial_config))
        model = SpatialBrownianModel(cfg)
        history = model.run_simulation()
        total = float(model.num_individuals)
        metrics[strategy.name] = {
            "peak_infectious": float(np.max(history["I"])),
            "peak_day": int(np.argmax(history["I"])),
            "attack_rate": float((total - history["S"][-1]) / total),
            "mean_isolated": float(np.mean(history["isolated"])),
        }
        logger.info("spatial strategy %s: peak I=%.1f", strategy.name, metrics[strategy.name]["peak_infectious"])

    baseline_peak = metrics["no_isolation"]["peak_infectious"] if "no_isolation" in metrics else None
    lines = ["Spatial isolation strategy comparison", "=" * 40, ""]
    for name, values in metrics.items():
        inhibition = float("nan")
        if baseline_peak:
            inhibition = 100.0 * (1.0 - values["peak_infectious"] / baseline_peak)
        lines.append(
            f"{name:<22} peak I={values['peak_infectious']:8.1f} (day {values['peak_day']:3d})  "
            f"attack rate={values['attack_rate']:.4f}  mean isolated={values['mean_isolated']:8.1f}  "
            f"peak inhibition={inhibition:6.2f}%"
        )
    _ensure_parent(output_path)
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return metrics
