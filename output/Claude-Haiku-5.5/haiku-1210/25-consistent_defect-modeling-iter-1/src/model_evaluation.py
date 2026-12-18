"""Model evaluation: sensitivity analysis, prediction error and latent-period study."""

import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from config import SEIR_DEFAULTS, SIR_DEFAULTS
from models.seir_model import SEIRModel
from models.sir_model import SIRModel


@dataclass
class PredictionEvaluation:
    """Prediction error metrics of one model."""

    model_name: str
    mse: float
    mae: float


@dataclass
class LatentPeriodComparison:
    """Epidemic outcomes of an SEIR model with or without latent infectiousness."""

    scenario: str
    latent_infectious: bool
    peak_infected: float
    peak_day: float
    final_size: float
    r0_basic: float


def _write_lines(path, lines):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def _epidemic_metrics(infected, susceptible, population, time):
    """Return (peak infected, peak day, final epidemic size)."""
    peak_index = int(np.argmax(infected))
    return (float(infected[peak_index]), float(time[peak_index]),
            float(population - susceptible[-1]))


# ------------------------------------------------------------ prediction error
def evaluate_prediction(model_name, observed, predicted):
    """Compute MSE and MAE between observed and predicted series.

    Non-finite pairs are ignored.  Raises ValueError if nothing is comparable.
    """
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(obs.size, pred.size)
    obs, pred = obs[:n], pred[:n]
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        raise ValueError(f"no comparable points for model {model_name}")
    error = pred[mask] - obs[mask]
    return PredictionEvaluation(model_name, float(np.mean(error ** 2)),
                                float(np.mean(np.abs(error))))


def compare_models(observed, predictions, output_path):
    """Evaluate several models against the same observations and save a report.

    Args:
        observed: observed series.
        predictions: dict model name -> predicted series (at least two entries).
        output_path: text file to write.

    Returns:
        dict model name -> PredictionEvaluation.
    """
    if len(predictions) < 2:
        raise ValueError("at least two models are required for a comparison")
    evaluations = {name: evaluate_prediction(name, observed, pred)
                   for name, pred in predictions.items()}
    best = min(evaluations.values(), key=lambda e: e.mse)
    lines = ["Model comparison (prediction error on infectious counts)", ""]
    lines.append(f"{'model':<12}{'MSE':>18}{'MAE':>18}")
    for name, evaluation in evaluations.items():
        lines.append(f"{name:<12}{evaluation.mse:>18.4f}{evaluation.mae:>18.4f}")
    lines.extend(["", f"Most accurate model (lowest MSE): {best.model_name}"])
    _write_lines(output_path, lines)
    return evaluations


# ---------------------------------------------------------------- sensitivity
def _simulate_metrics(model_name, config):
    if model_name == "SIR":
        model = SIRModel(config)
        result = model.run_simulation()
        r0 = model.basic_reproduction_number
        population = model.N
    else:
        model = SEIRModel(config)
        result = model.run_simulation()
        r0 = model.basic_reproduction_number
        population = model.N
    peak, peak_day, final = _epidemic_metrics(result["I"], result["S"],
                                              population, result["time"]
                                              if "time" in result
                                              else np.arange(len(result["S"])))
    return r0, peak, peak_day, final


def sensitivity_analysis(output_csv, summary_path,
                         variations=(-0.2, -0.1, 0.1, 0.2)):
    """One-at-a-time sensitivity of SIR and SEIR outcomes to parameter changes.

    Every parameter is varied by the given relative amounts; the peak number of
    infectious individuals, peak day, final size and R0 are recorded.

    Returns:
        pandas.DataFrame that is also written to output_csv; a summary of the
        largest relative change in peak infection is written to summary_path.
    """
    specs = [
        ("SIR", SIR_DEFAULTS, ["beta", "gamma"]),
        ("SEIR", SEIR_DEFAULTS, ["beta", "sigma", "gamma", "r"]),
    ]
    rows = []
    for model_name, defaults, parameters in specs:
        for parameter in parameters:
            base_value = float(defaults[parameter])
            for variation in (0.0,) + tuple(variations):
                cfg = dict(defaults)
                cfg[parameter] = base_value * (1.0 + variation)
                r0, peak, peak_day, final = _simulate_metrics(model_name, cfg)
                rows.append({
                    "model": model_name,
                    "parameter": parameter,
                    "variation_percent": round(variation * 100.0, 3),
                    "parameter_value": cfg[parameter],
                    "basic_reproduction_number": r0,
                    "peak_infected": peak,
                    "peak_day": peak_day,
                    "final_size": final,
                })
    frame = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(os.path.abspath(output_csv)), exist_ok=True)
    frame.to_csv(output_csv, index=False)

    lines = ["Sensitivity analysis summary",
             "Metric: relative change of peak infected versus the baseline", ""]
    for model_name, _defaults, parameters in specs:
        for parameter in parameters:
            subset = frame[(frame["model"] == model_name) &
                           (frame["parameter"] == parameter)]
            base = subset.loc[subset["variation_percent"] == 0.0, "peak_infected"].iloc[0]
            varied = subset.loc[subset["variation_percent"] != 0.0, "peak_infected"]
            if base > 0:
                max_change = float(np.max(np.abs(varied - base)) / base * 100.0)
            else:
                max_change = float("nan")
            lines.append(f"{model_name} {parameter}: max |change in peak| = "
                         f"{max_change:.2f}% over variations {list(variations)}")
    _write_lines(summary_path, lines)
    return frame


# ------------------------------------------------------- latent infectiousness
def compare_latent_period(output_path):
    """Compare SEIR models without and with infectiousness during the latent period.

    Returns:
        list of two LatentPeriodComparison objects (without, with).
    """
    results = []
    for flag in (False, True):
        cfg = dict(SEIR_DEFAULTS, latent_infectious=flag)
        model = SEIRModel(cfg)
        sim = model.run_simulation()
        peak, peak_day, final = _epidemic_metrics(sim["I"], sim["S"], model.N, sim["time"])
        results.append(LatentPeriodComparison(
            scenario="latent period infectious" if flag else "latent period not infectious",
            latent_infectious=flag,
            peak_infected=peak,
            peak_day=peak_day,
            final_size=final,
            r0_basic=sim["R0_basic"],
        ))
    lines = ["Latent period infectiousness comparison", ""]
    for item in results:
        lines.extend([
            f"Scenario: {item.scenario}",
            f"  latent_infectious: {item.latent_infectious}",
            f"  basic reproduction number: {item.r0_basic:.4f}",
            f"  peak infected: {item.peak_infected:.2f}",
            f"  peak day: {item.peak_day:.1f}",
            f"  final epidemic size: {item.final_size:.2f}",
            "",
        ])
    difference = results[1].peak_infected - results[0].peak_infected
    lines.append(f"Peak difference (infectious latent - non-infectious latent): {difference:.2f}")
    _write_lines(output_path, lines)
    return results
