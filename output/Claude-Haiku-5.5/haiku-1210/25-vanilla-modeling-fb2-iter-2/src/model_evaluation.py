"""Model evaluation: sensitivity analysis, prediction metrics, model and
latent-period comparisons."""

import logging
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


@dataclass
class PredictionMetric:
    """Mean squared error and mean absolute error of a prediction."""

    mse: float
    mae: float


@dataclass
class LatentPeriodComparison:
    """Outcome of one SEIR variant with or without latent-period infectiousness."""

    withInfectiousLatentPeriod: bool
    latent_infectiousness: float
    peak_infectious: float
    peak_day: int
    final_recovered: float
    outputFile: str


def compute_prediction_metrics(observed, predicted):
    """Return PredictionMetric(mse, mae) between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    if obs.size == 0:
        raise ValueError("cannot compute metrics on empty series")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("series contain non-finite values")
    error = pred - obs
    return PredictionMetric(mse=float(np.mean(error ** 2)),
                            mae=float(np.mean(np.abs(error))))


def _seir_summary(config):
    """Run SEIR and summarise peak infection and final recovered counts."""
    result = SEIRModel(config).run_simulation()
    infectious = result["I"]
    peak_index = int(np.argmax(infectious))
    return {
        "peak_I": float(infectious[peak_index]),
        "peak_day": peak_index,
        "final_R": float(result["R"][-1]),
        "R0": float(result["R0_basic"]),
    }


def run_sensitivity_analysis(base_config, csv_path, summary_path,
                             perturbation=0.1, parameters=SENSITIVITY_PARAMETERS):
    """Perturb each parameter by +/- ``perturbation`` (relative) and record the
    effect on peak infection, peak day and final recovered count.

    Writes a CSV (csv_path) and a text summary with elasticities (summary_path).
    Returns the results as a pandas DataFrame.
    """
    if not 0 < perturbation < 1:
        raise ValueError("perturbation must be in (0, 1)")
    baseline = _seir_summary(base_config)
    rows = []
    elasticities = {}
    for name in parameters:
        if name not in base_config or base_config[name] is None:
            raise ValueError(f"base configuration lacks parameter '{name}'")
        base_value = float(base_config[name])
        outcomes = {}
        for sign in (-1, 1):
            cfg = dict(base_config)
            cfg[name] = base_value * (1.0 + sign * perturbation)
            summary = _seir_summary(cfg)
            outcomes[sign] = summary
            rows.append({
                "parameter": name,
                "perturbation_percent": sign * perturbation * 100.0,
                "base_value": base_value,
                "perturbed_value": cfg[name],
                "peak_infectious": summary["peak_I"],
                "peak_day": summary["peak_day"],
                "final_recovered": summary["final_R"],
                "R0_basic": summary["R0"],
                "rel_change_peak_infectious_pct": _pct(summary["peak_I"],
                                                       baseline["peak_I"]),
                "rel_change_final_recovered_pct": _pct(summary["final_R"],
                                                       baseline["final_R"]),
            })
        if baseline["final_R"] != 0:
            elasticity = ((outcomes[1]["final_R"] - outcomes[-1]["final_R"])
                          / baseline["final_R"]) / (2.0 * perturbation)
        else:
            elasticity = 0.0
        elasticities[name] = elasticity

    frame = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(csv_path), exist_ok=True)
    frame.to_csv(csv_path, index=False)

    ranking = sorted(elasticities.items(), key=lambda item: -abs(item[1]))
    os.makedirs(os.path.dirname(summary_path), exist_ok=True)
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("Sensitivity analysis summary (SEIR, final recovered count)\n")
        handle.write(f"Perturbation: +/-{perturbation * 100:.0f}% per parameter\n")
        handle.write(f"Baseline: peak infectious={baseline['peak_I']:.2f}, "
                     f"peak day={baseline['peak_day']}, "
                     f"final recovered={baseline['final_R']:.2f}, "
                     f"R0={baseline['R0']:.3f}\n\n")
        handle.write("Elasticity of final recovered count (relative change per relative change):\n")
        for name, value in ranking:
            handle.write(f"  {name:<6}: {value:+.4f}\n")
        most = ranking[0][0] if ranking else "n/a"
        handle.write(f"\nMost influential parameter: {most}\n")
    return frame


def _pct(value, reference):
    """Relative change in percent (0 when the reference is zero)."""
    if reference == 0:
        return 0.0
    return (value - reference) / reference * 100.0


def predict_with_estimates(observed, sir_estimate, seir_estimate, N):
    """Predict I and R over the observed period using the fitted parameters.

    Args:
        observed: dict with arrays "E", "I", "R" (day 0..T).
        sir_estimate, seir_estimate: ParameterEstimationResult objects.
        N: total population.

    Returns:
        dict model name -> {"I": array, "R": array}.
    """
    days = len(observed["I"]) - 1
    I0 = float(observed["I"][0])
    R0 = float(observed["R"][0])
    E0 = float(observed["E"][0])
    sir = SIRModel({
        "N": int(N), "beta": sir_estimate.estimatedBeta,
        "gamma": sir_estimate.estimatedGamma, "S0": None,
        "I0": I0, "R0": R0, "days": days, "dt": 1.0,
    }).run_simulation()
    seir = SEIRModel({
        "N": int(N), "beta": seir_estimate.estimatedBeta, "r": 1.0,
        "sigma": seir_estimate.estimatedSigma, "gamma": seir_estimate.estimatedGamma,
        "S0": None, "E0": E0, "I0": I0, "R0": R0, "days": days, "dt": 1.0,
    }).run_simulation()
    return {
        "SIR": {"I": sir["I"], "R": sir["R"]},
        "SEIR": {"I": seir["I"], "R": seir["R"]},
    }


def compare_models(observed, predictions, output_path):
    """Compute MSE/MAE of each model on I and R and pick the best model.

    The best model minimises the mean of the I and R MSE values.

    Returns:
        dict with "metrics" (name -> dict of PredictionMetric values) and "best".
    """
    metrics = {}
    for name, pred in predictions.items():
        m_i = compute_prediction_metrics(observed["I"], pred["I"])
        m_r = compute_prediction_metrics(observed["R"], pred["R"])
        metrics[name] = {
            "I": m_i,
            "R": m_r,
            "mean_mse": (m_i.mse + m_r.mse) / 2.0,
        }
    best = min(metrics, key=lambda name: metrics[name]["mean_mse"])

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("Model comparison (prediction accuracy against Hubei data)\n")
        handle.write("=" * 60 + "\n")
        for name, values in metrics.items():
            handle.write(f"Model: {name}\n")
            handle.write(f"  Active infectious I : MSE={values['I'].mse:.4e}  "
                         f"MAE={values['I'].mae:.4f}\n")
            handle.write(f"  Cumulative recovered R: MSE={values['R'].mse:.4e}  "
                         f"MAE={values['R'].mae:.4f}\n")
            handle.write(f"  Mean MSE            : {values['mean_mse']:.4e}\n\n")
        handle.write(f"Best model (lowest mean MSE): {best}\n")
    logger.info("best model: %s", best)
    return {"metrics": metrics, "best": best}


def latent_period_comparison(base_config, output_path, latent_values=(0.0, 0.5)):
    """Compare SEIR variants with and without infectiousness in the latent period.

    Returns:
        list of LatentPeriodComparison objects; also writes ``output_path``.
    """
    results = []
    for eps in latent_values:
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = float(eps)
        model_result = SEIRModel(cfg).run_simulation()
        infectious = model_result["I"]
        peak_index = int(np.argmax(infectious))
        results.append(LatentPeriodComparison(
            withInfectiousLatentPeriod=eps > 0,
            latent_infectiousness=float(eps),
            peak_infectious=float(infectious[peak_index]),
            peak_day=peak_index,
            final_recovered=float(model_result["R"][-1]),
            outputFile=output_path,
        ))

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    baseline = results[0].final_recovered if results else 0.0
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("Latent-period infectiousness comparison (SEIR)\n")
        handle.write("=" * 60 + "\n")
        for item in results:
            label = "with infectious latent period" if item.withInfectiousLatentPeriod \
                else "without infectious latent period"
            handle.write(f"{label} (latent infectiousness = {item.latent_infectiousness}):\n")
            handle.write(f"  peak infectious : {item.peak_infectious:.2f}\n")
            handle.write(f"  peak day        : {item.peak_day}\n")
            handle.write(f"  final recovered : {item.final_recovered:.2f}\n")
            if baseline:
                change = (item.final_recovered - baseline) / baseline * 100.0
                handle.write(f"  change vs. baseline final recovered: {change:+.2f}%\n")
            handle.write("\n")
    return results
