"""Model evaluation: prediction error metrics, sensitivity analysis and
comparison of infectiousness during the latent period."""

import logging
import os
from dataclasses import dataclass
from typing import Dict, List

import numpy as np
import pandas as pd

from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


def _pair(observed, predicted):
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted series must be non-empty and equal in length")
    return obs, pred


def compute_mse(observed, predicted) -> float:
    """Mean squared error."""
    obs, pred = _pair(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def compute_mae(observed, predicted) -> float:
    """Mean absolute error."""
    obs, pred = _pair(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


@dataclass
class ModelEvaluation:
    """Prediction accuracy of one model."""
    modelName: str
    mse: float
    mae: float


class ModelEvaluator:
    """Compares prediction accuracy of several models against observations."""

    metricNames = ["MSE", "MAE"]

    def evaluate(self, model_name: str, observed, predicted) -> ModelEvaluation:
        """Compute MSE and MAE for one model."""
        return ModelEvaluation(model_name, compute_mse(observed, predicted),
                               compute_mae(observed, predicted))

    def compare(self, observed, predictions: Dict[str, np.ndarray]) -> List[ModelEvaluation]:
        """Evaluate every model and return results sorted by MSE (best first)."""
        results = [self.evaluate(name, observed, pred) for name, pred in predictions.items()]
        return sorted(results, key=lambda ev: ev.mse)


def write_model_comparison(path: str, evaluations: List[ModelEvaluation],
                           notes: List[str]) -> None:
    """Write the model comparison table to a text file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("Model prediction accuracy (against observed infectious cases)\n")
        handle.write("=" * 60 + "\n")
        handle.write(f"{'model':<12}{'MSE':>20}{'MAE':>20}\n")
        for ev in evaluations:
            handle.write(f"{ev.modelName:<12}{ev.mse:>20.6g}{ev.mae:>20.6g}\n")
        if evaluations:
            handle.write(f"\nBest model by MSE: {evaluations[0].modelName}\n")
        for note in notes:
            handle.write(f"- {note}\n")


def summarize_epidemic(result: dict, population: float) -> dict:
    """Peak infectious count, peak day and final epidemic size."""
    infected = np.asarray(result["I"], dtype=float)
    peak_idx = int(np.argmax(infected))
    final_r = float(np.asarray(result["R"], dtype=float)[-1])
    return {
        "peak_infected": float(infected[peak_idx]),
        "peak_day": peak_idx,
        "final_size": final_r,
        "final_size_fraction": final_r / population,
    }


def _relative(value: float, base: float) -> float:
    return (value - base) / base if base != 0 else float("nan")


def run_sensitivity_analysis(csv_path: str, summary_path: str,
                             ratio: float = 0.1) -> pd.DataFrame:
    """One-at-a-time sensitivity analysis of the SEIR model (+/- ratio perturbation).

    Sensitivity index = relative change of output / relative change of parameter.
    """
    base_cfg = dict(SEIR_DEFAULTS)
    base_model = SEIRModel(base_cfg)
    base_summary = summarize_epidemic(base_model.run_simulation(), base_model.N)
    rows = []
    for name in SENSITIVITY_PARAMETERS:
        base_value = float(base_cfg[name])
        for sign in (-1.0, 1.0):
            cfg = dict(base_cfg)
            cfg[name] = base_value * (1.0 + sign * ratio)
            model = SEIRModel(cfg)
            summary = summarize_epidemic(model.run_simulation(), model.N)
            d_peak = _relative(summary["peak_infected"], base_summary["peak_infected"])
            d_final = _relative(summary["final_size"], base_summary["final_size"])
            rows.append({
                "parameter": name,
                "perturbation_pct": sign * ratio * 100.0,
                "value": cfg[name],
                "peak_infected": summary["peak_infected"],
                "peak_day": summary["peak_day"],
                "final_size": summary["final_size"],
                "sensitivity_index_peak": d_peak / (sign * ratio),
                "sensitivity_index_final": d_final / (sign * ratio),
            })
    df = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
    df.to_csv(csv_path, index=False)

    os.makedirs(os.path.dirname(os.path.abspath(summary_path)), exist_ok=True)
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("Sensitivity analysis summary (SEIR model, +/-"
                     f"{ratio * 100:.0f}% perturbation)\n")
        handle.write(f"Baseline peak infected: {base_summary['peak_infected']:.2f} "
                     f"on day {base_summary['peak_day']}\n")
        handle.write(f"Baseline final size: {base_summary['final_size']:.2f}\n\n")
        for name in SENSITIVITY_PARAMETERS:
            subset = df[df["parameter"] == name]
            peak_index = float(subset["sensitivity_index_peak"].abs().mean())
            final_index = float(subset["sensitivity_index_final"].abs().mean())
            handle.write(f"{name}: mean |S| (peak) = {peak_index:.3f}, "
                         f"mean |S| (final size) = {final_index:.3f}\n")
        ranking = df.groupby("parameter")["sensitivity_index_final"].apply(
            lambda s: float(s.abs().mean())).sort_values(ascending=False)
        handle.write("\nMost influential parameter on final size: "
                     f"{ranking.index[0]}\n")
    logger.info("sensitivity analysis written to %s", csv_path)
    return df


def compare_latent_infectiousness(path: str) -> dict:
    """Compare SEIR runs without and with infectiousness during the latent period."""
    base_cfg = dict(SEIR_DEFAULTS)
    results = {}
    for flag in (False, True):
        cfg = dict(base_cfg)
        cfg["latent_infectiousness"] = flag
        model = SEIRModel(cfg)
        output = model.run_simulation()
        summary = summarize_epidemic(output, model.N)
        summary["R0_basic"] = output["R0_basic"]
        results["with_latent" if flag else "without_latent"] = summary

    off, on = results["without_latent"], results["with_latent"]
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("Infectiousness during the incubation (latent) period\n")
        handle.write("=" * 60 + "\n")
        handle.write(f"{'metric':<24}{'without latent':>18}{'with latent':>18}\n")
        for key in ("R0_basic", "peak_infected", "peak_day", "final_size_fraction"):
            handle.write(f"{key:<24}{off[key]:>18.6g}{on[key]:>18.6g}\n")
        handle.write("\nIncluding latent-period infectiousness "
                     f"changes the peak infected count by "
                     f"{_relative(on['peak_infected'], off['peak_infected']) * 100:.2f}%.\n")
    return results
