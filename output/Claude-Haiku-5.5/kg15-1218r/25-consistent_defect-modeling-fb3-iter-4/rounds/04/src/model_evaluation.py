"""Model evaluation: prediction metrics, sensitivity analysis, latent-period comparison
and the analysis report writer."""
from __future__ import annotations

import logging
import math
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)


@dataclass
class PredictionMetrics:
    """Mean squared error and mean absolute error of a prediction."""

    mse: float
    mae: float


def compute_metrics(observed, predicted) -> PredictionMetrics:
    """Compute MSE and MAE between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    if obs.size == 0:
        raise ValueError("cannot compute metrics for empty series")
    diff = pred - obs
    return PredictionMetrics(float(np.mean(diff ** 2)), float(np.mean(np.abs(diff))))


def summarize_epidemic(time, infectious, recovered) -> dict:
    """Peak size, peak day and final recovered count of an epidemic curve."""
    time = np.asarray(time, dtype=float)
    infectious = np.asarray(infectious, dtype=float)
    recovered = np.asarray(recovered, dtype=float)
    peak = int(np.argmax(infectious))
    return {
        "peak_infected": float(infectious[peak]),
        "peak_day": float(time[peak]),
        "final_recovered": float(recovered[-1]),
    }


class ModelEvaluator:
    """Compares prediction accuracy across models."""

    comparison_criteria = "MSE and MAE between predicted and observed daily active infected cases"

    def evaluate(self, observed, predictions: dict) -> dict[str, PredictionMetrics]:
        if len(predictions) < 2:
            raise ValueError("at least two models are required for a comparison")
        return {name: compute_metrics(observed, pred) for name, pred in predictions.items()}

    def write_comparison(self, path: str, metrics: dict[str, PredictionMetrics]) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        ranking = sorted(metrics.items(), key=lambda item: item[1].mse)
        lines = [
            "Model prediction comparison",
            f"Criteria: {self.comparison_criteria}",
            "model\tMSE\tMAE\trank_by_MSE",
        ]
        for rank, (name, m) in enumerate(ranking, start=1):
            lines.append(f"{name}\t{m.mse:.6g}\t{m.mae:.6g}\t{rank}")
        if ranking:
            lines.append(f"Best model by MSE: {ranking[0][0]}")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")


class SensitivityAnalysis:
    """One-at-a-time parameter sensitivity analysis for the SIR and SEIR models."""

    DEFAULT_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)
    SIR_PARAMETERS = ("beta", "gamma")
    SEIR_PARAMETERS = ("beta", "sigma", "gamma", "r")

    def __init__(self, factors=DEFAULT_FACTORS) -> None:
        self.factors = tuple(float(f) for f in factors)

    @staticmethod
    def _row(model: str, parameter: str, factor: float, value: float, out: dict) -> dict:
        summary = summarize_epidemic(out["time"], out["I"], out["R"])
        return {
            "model": model,
            "parameter": parameter,
            "factor": factor,
            "parameter_value": value,
            **summary,
        }

    def run(self, sir_config: dict, seir_config: dict) -> pd.DataFrame:
        rows = []
        for param in self.SIR_PARAMETERS:
            base = float(sir_config[param])
            for factor in self.factors:
                cfg = dict(sir_config)
                cfg[param] = base * factor
                out = SIRModel(cfg).run_simulation()
                rows.append(self._row("SIR", param, factor, cfg[param], out))
        for param in self.SEIR_PARAMETERS:
            base = float(seir_config[param])
            for factor in self.factors:
                cfg = dict(seir_config)
                cfg[param] = base * factor
                out = SEIRModel(cfg).run_simulation()
                rows.append(self._row("SEIR", param, factor, cfg[param], out))
        return pd.DataFrame(rows)

    @staticmethod
    def variation_summary(df: pd.DataFrame) -> dict[str, dict[str, float]]:
        """Relative variation range (max-min)/baseline of peak size and final size."""
        result: dict[str, dict[str, float]] = {}
        for (model, param), group in df.groupby(["model", "parameter"]):
            base_rows = group[np.isclose(group["factor"], 1.0)]
            if base_rows.empty:
                continue
            base = base_rows.iloc[0]
            entry = {}
            for metric in ("peak_infected", "final_recovered"):
                baseline = float(base[metric])
                spread = float(group[metric].max() - group[metric].min())
                entry[metric] = spread / baseline if baseline > 0 else math.nan
            result[f"{model}:{param}"] = entry
        return result

    def write_outputs(self, df: pd.DataFrame, variation: dict, csv_path: str,
                      summary_path: str) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
        df.to_csv(csv_path, index=False)
        lines = [
            "Sensitivity analysis summary",
            f"Variation factors: {', '.join(str(f) for f in self.factors)}",
            "Relative range = (max - min) / baseline over the variation factors.",
            "",
            "model:parameter\trelative_range_peak_infected\trelative_range_final_recovered",
        ]
        for key, entry in variation.items():
            lines.append(f"{key}\t{entry['peak_infected']:.4f}\t{entry['final_recovered']:.4f}")
        with open(summary_path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")


def compare_latent_infectiousness(seir_config: dict, path: str) -> dict:
    """Compare SEIR runs without and with infectiousness during the latent period."""
    results = {}
    for flag, label in ((False, "without_latent_infectiousness"),
                        (True, "with_latent_infectiousness")):
        cfg = dict(seir_config)
        cfg["infectious_in_latent"] = flag
        out = SEIRModel(cfg).run_simulation()
        summary = summarize_epidemic(out["time"], out["I"], out["R"])
        summary["basic_reproduction_number"] = out["R0_basic"]
        results[label] = summary

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    without = results["without_latent_infectiousness"]
    with_latent = results["with_latent_infectiousness"]
    lines = [
        "Latent-period infectiousness comparison (SEIR, PRD parameters)",
        "scenario\tpeak_infected\tpeak_day\tfinal_recovered\tbasic_reproduction_number",
    ]
    for label, s in results.items():
        lines.append(f"{label}\t{s['peak_infected']:.2f}\t{s['peak_day']:.0f}\t"
                     f"{s['final_recovered']:.2f}\t{s['basic_reproduction_number']:.4f}")
    lines.append("")
    lines.append(
        f"Peak infected difference (with - without): "
        f"{with_latent['peak_infected'] - without['peak_infected']:.2f}"
    )
    lines.append(
        f"Final recovered difference (with - without): "
        f"{with_latent['final_recovered'] - without['final_recovered']:.2f}"
    )
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return results


def write_text_report(path: str, sections: list[tuple[str, list[str]]]) -> None:
    """Write a titled plain-text report made of sections of lines."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        for title, lines in sections:
            handle.write(title + "\n")
            handle.write("-" * len(title) + "\n")
            for line in lines:
                handle.write(line + "\n")
            handle.write("\n")
