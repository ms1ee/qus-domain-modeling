"""Prediction error metrics, sensitivity analysis and latent-period infectiousness comparison."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from config import write_text
from models.seir_model import SEIRModel

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
ELASTICITY_STEP = 0.1


@dataclass
class PredictionMetric:
    """Error metrics of one model against observations."""

    model_name: str
    mse: float
    mae: float


@dataclass
class LatentPeriodComparison:
    """Peak infection with and without infectiousness in the latent period."""

    file_path: str
    peak_difference: float
    peak_without: float
    peak_with: float


def compute_errors(observed, predicted):
    """Return (MSE, MAE) between observed and predicted arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    if obs.size == 0:
        raise ValueError("cannot compute errors on empty arrays")
    difference = pred - obs
    return float(np.mean(difference ** 2)), float(np.mean(np.abs(difference)))


def peak_summary(result):
    """Return (peak infected count, day of peak) from a simulation result dict."""
    infected = np.asarray(result["I"], dtype=float)
    index = int(np.argmax(infected))
    return float(infected[index]), int(np.asarray(result["time"])[index])


def write_model_comparison(path, observed_label, observed, predictions):
    """Compute MSE/MAE for each model and write a comparison report.

    Returns:
        (list of PredictionMetric, conclusion string)
    """
    if not predictions:
        raise ValueError("no model predictions supplied")
    metrics = [PredictionMetric(name, *compute_errors(observed, prediction))
               for name, prediction in predictions.items()]
    best = min(metrics, key=lambda metric: metric.mse)
    worst = max(metrics, key=lambda metric: metric.mse)
    conclusion = (f"Best prediction accuracy (lowest MSE): {best.model_name} "
                  f"(MSE={best.mse:.4g}, MAE={best.mae:.4g}); least accurate: "
                  f"{worst.model_name} (MSE={worst.mse:.4g}).")
    lines = ["Model prediction accuracy comparison", f"Observed series: {observed_label}",
             f"Observations: {len(np.asarray(observed))}", "",
             f"{'model':<12}{'MSE':>18}{'MAE':>18}"]
    for metric in metrics:
        lines.append(f"{metric.model_name:<12}{metric.mse:>18.6g}{metric.mae:>18.6g}")
    lines += ["", "Conclusion: " + conclusion]
    write_text(path, lines)
    return metrics, conclusion


def _seir_outcome(config):
    """Run SEIR with config and return peak and final-size metrics."""
    model = SEIRModel(config)
    result = model.run_simulation()
    peak, peak_day = peak_summary(result)
    return {
        "peak_infected": peak,
        "peak_day": peak_day,
        "final_recovered_fraction": float(result["R"][-1]) / model.N,
    }


def run_sensitivity_analysis(base_config, csv_path, summary_path,
                             variations=(-0.2, -0.1, 0.1, 0.2),
                             parameters=SENSITIVITY_PARAMETERS):
    """Vary each parameter by the given relative fractions and record SEIR outcomes.

    Writes a CSV table of all runs and a summary with peak-infection elasticities
    (central difference at +/-10 percent).

    Returns:
        (list of row dicts, dict of elasticities keyed by parameter name)
    """
    base_model = SEIRModel(base_config)
    base_values = {"beta": base_model.beta, "sigma": base_model.sigma,
                   "gamma": base_model.gamma, "r": base_model.r}
    base_outcome = _seir_outcome(base_config)
    rows = []
    for name in parameters:
        for variation in variations:
            value = base_values[name] * (1.0 + variation)
            outcome = _seir_outcome({**base_config, name: value})
            rows.append({"parameter": name, "variation_percent": variation * 100.0,
                         "parameter_value": value, **outcome})
    elasticities = {}
    for name in parameters:
        plus = _seir_outcome({**base_config,
                              name: base_values[name] * (1.0 + ELASTICITY_STEP)})
        minus = _seir_outcome({**base_config,
                               name: base_values[name] * (1.0 - ELASTICITY_STEP)})
        base_peak = base_outcome["peak_infected"]
        if base_peak > 0:
            elasticities[name] = ((plus["peak_infected"] - minus["peak_infected"])
                                  / (2.0 * ELASTICITY_STEP * base_peak))
        else:
            elasticities[name] = 0.0

    pd.DataFrame(rows).to_csv(csv_path, index=False)
    ranking = sorted(elasticities.items(), key=lambda item: abs(item[1]), reverse=True)
    lines = ["Sensitivity analysis summary (SEIR peak infected count)",
             f"Base peak infected: {base_outcome['peak_infected']:.2f} "
             f"on day {base_outcome['peak_day']}",
             f"Base final recovered fraction: {base_outcome['final_recovered_fraction']:.4f}",
             "", "Elasticity of peak infected with respect to each parameter:"]
    for name, value in ranking:
        lines.append(f"  {name}: {value:+.4f}")
    lines += ["", "Most influential parameter: " + ranking[0][0],
              "Variation table: see sensitivity_analysis.csv"]
    write_text(summary_path, lines)
    return rows, elasticities


def write_latent_period_comparison(base_config, path):
    """Compare SEIR runs without and with infectiousness during the latent period."""
    without = SEIRModel({**base_config, "include_latent_infectiousness": False})
    with_latent = SEIRModel({**base_config, "include_latent_infectiousness": True})
    result_without = without.run_simulation()
    result_with = with_latent.run_simulation()
    peak_without, day_without = peak_summary(result_without)
    peak_with, day_with = peak_summary(result_with)
    difference = peak_with - peak_without
    lines = [
        "Latent period infectiousness comparison (SEIR)",
        f"Relative infectiousness of exposed individuals: {with_latent.latent_infectiousness}",
        "",
        f"{'scenario':<28}{'R0':>10}{'peak I':>14}{'peak day':>10}{'final R':>14}",
        f"{'without latent infectiousness':<28}{without.R0_basic:>10.4f}"
        f"{peak_without:>14.2f}{day_without:>10d}{result_without['R'][-1]:>14.2f}",
        f"{'with latent infectiousness':<28}{with_latent.R0_basic:>10.4f}"
        f"{peak_with:>14.2f}{day_with:>10d}{result_with['R'][-1]:>14.2f}",
        "",
        f"Peak difference (with - without): {difference:+.2f}",
    ]
    write_text(path, lines)
    return LatentPeriodComparison(path, float(difference), peak_without, peak_with)
