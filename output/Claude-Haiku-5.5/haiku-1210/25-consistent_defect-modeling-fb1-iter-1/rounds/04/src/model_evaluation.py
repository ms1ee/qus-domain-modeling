"""Model evaluation: prediction error metrics, parameter sensitivity, latent-period
comparison and the comparison reports written to output/results."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from io_utils import write_lines
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from models.validation import merge_config, safe_ratio

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


@dataclass
class EvaluationResult:
    """Prediction error of one model against observations."""

    modelName: str
    mse: float
    mae: float
    sampleCount: int


@dataclass
class LatentPeriodComparison:
    """Peak infectious counts with and without infectiousness in the latent period."""

    peakInfectiousWithLatent: float
    peakInfectiousWithoutLatent: float
    peakDayWithLatent: int
    peakDayWithoutLatent: int
    finalSizeWithLatent: float
    finalSizeWithoutLatent: float
    outputFile: str


def _align(observed, predicted):
    """Trim both series to a common length and drop non-finite pairs."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    n = min(obs.size, pred.size)
    if n == 0:
        raise ValueError("observed and predicted series must not be empty")
    obs, pred = obs[:n], pred[:n]
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        raise ValueError("no finite pairs available for evaluation")
    return obs[mask], pred[mask]


def mean_squared_error(observed, predicted) -> float:
    """Mean squared error between two series."""
    obs, pred = _align(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def mean_absolute_error(observed, predicted) -> float:
    """Mean absolute error between two series."""
    obs, pred = _align(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


class ModelEvaluator:
    """Computes and ranks prediction errors of several models."""

    def __init__(self, evaluator_name: str = "ModelEvaluator") -> None:
        self.evaluator_name = evaluator_name

    def evaluate(self, model_name: str, observed, predicted) -> EvaluationResult:
        """Compute MSE and MAE for one model."""
        obs, pred = _align(observed, predicted)
        return EvaluationResult(model_name,
                                float(np.mean((obs - pred) ** 2)),
                                float(np.mean(np.abs(obs - pred))),
                                int(obs.size))

    def compare(self, observed, predictions: Dict[str, Any]) -> List[EvaluationResult]:
        """Evaluate several models and return results sorted by MSE (best first)."""
        results = [self.evaluate(name, observed, pred) for name, pred in predictions.items()]
        return sorted(results, key=lambda r: r.mse)


def write_model_comparison(path: str, results: List[EvaluationResult],
                           observed_name: str) -> str:
    """Write output/results/model_comparison.txt."""
    lines = [
        "Model prediction accuracy comparison",
        f"Observed series: {observed_name}",
        "",
        f"{'model':<26}{'MSE':>18}{'MAE':>18}{'samples':>10}",
    ]
    for r in results:
        lines.append(f"{r.modelName:<26}{r.mse:>18.6g}{r.mae:>18.6g}{r.sampleCount:>10d}")
    if results:
        lines += ["", f"Most accurate model (lowest MSE): {results[0].modelName}"]
    return write_lines(path, lines)


def _seir_outputs(config: Dict[str, Any]) -> Dict[str, float]:
    """Run SEIR and return headline outputs."""
    res = SEIRModel(config).run_simulation()
    return {
        "peak": float(np.max(res["I"])),
        "final": float(res["R"][-1]),
        "r0": float(res["R0_basic"]),
    }


def run_sensitivity_analysis(base_config: Optional[Dict[str, Any]] = None,
                             perturbation: float = 0.1,
                             parameters=SENSITIVITY_PARAMETERS) -> pd.DataFrame:
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is decreased and increased by ``perturbation`` (relative).
    Output metrics are the peak infectious count and the final recovered count.

    Returns:
        DataFrame with one row per scenario (base, low, high per parameter).
    """
    if not 0 < perturbation < 1:
        raise ValueError("perturbation must lie in (0, 1)")
    base = merge_config(SEIR_DEFAULTS, base_config)
    base_out = _seir_outputs(base)
    rows = []
    for name in parameters:
        base_value = float(base[name])
        outputs = {}
        for label, factor in (("low", 1.0 - perturbation), ("high", 1.0 + perturbation)):
            cfg = dict(base)
            cfg[name] = base_value * factor
            outputs[label] = (base_value * factor, _seir_outputs(cfg))
        elasticity = safe_ratio(
            (outputs["high"][1]["peak"] - outputs["low"][1]["peak"]) / base_out["peak"]
            if base_out["peak"] else float("nan"),
            2.0 * perturbation)
        for label, (value, out) in outputs.items():
            rows.append({
                "parameterName": name,
                "baseValue": base_value,
                "perturbationRatio": perturbation,
                "scenario": label,
                "parameterValue": value,
                "peakInfectious": out["peak"],
                "finalRecovered": out["final"],
                "R0Basic": out["r0"],
                "peakChangeRatio": safe_ratio(out["peak"] - base_out["peak"], base_out["peak"]),
                "finalChangeRatio": safe_ratio(out["final"] - base_out["final"], base_out["final"]),
                "outputMetricChange": safe_ratio(out["peak"] - base_out["peak"], base_out["peak"]),
                "elasticityPeak": elasticity,
            })
    return pd.DataFrame(rows)


def write_sensitivity_summary(path: str, df: pd.DataFrame) -> str:
    """Write a text summary ranking parameters by sensitivity of the peak."""
    lines = ["Sensitivity analysis summary (SEIR model, peak infectious count)", ""]
    ranking = []
    for name, group in df.groupby("parameterName", sort=False):
        elasticity = float(group["elasticityPeak"].iloc[0])
        ranking.append((name, elasticity))
        lines.append(f"{name:<8} elasticity of peak infectious count: {elasticity:+.4f}")
    if ranking:
        most = max(ranking, key=lambda item: abs(item[1]) if np.isfinite(item[1]) else -1)
        lines += ["", f"Most influential parameter: {most[0]} (|elasticity| = {abs(most[1]):.4f})"]
    lines.append("Elasticity = relative change of peak / relative change of parameter.")
    return write_lines(path, lines)


def compare_latent_infectiousness(base_config: Optional[Dict[str, Any]] = None,
                                  latent_infectiousness: float = 1.0,
                                  output_file: str = "") -> LatentPeriodComparison:
    """Compare SEIR runs without and with infectiousness during the latent period.

    Args:
        base_config: SEIR overrides.
        latent_infectiousness: Relative infectiousness of exposed individuals in
            the "with latent infectiousness" scenario.
        output_file: Path recorded in the result.
    """
    base = merge_config(SEIR_DEFAULTS, base_config)
    out = {}
    for label, eps in (("with", latent_infectiousness), ("without", 0.0)):
        cfg = dict(base, exposed_infectiousness=eps)
        res = SEIRModel(cfg).run_simulation()
        out[label] = {
            "peak": float(np.max(res["I"])),
            "peak_day": int(np.argmax(res["I"])),
            "final": float(res["R"][-1]),
        }
    return LatentPeriodComparison(
        peakInfectiousWithLatent=out["with"]["peak"],
        peakInfectiousWithoutLatent=out["without"]["peak"],
        peakDayWithLatent=out["with"]["peak_day"],
        peakDayWithoutLatent=out["without"]["peak_day"],
        finalSizeWithLatent=out["with"]["final"],
        finalSizeWithoutLatent=out["without"]["final"],
        outputFile=output_file,
    )


def write_latent_comparison(path: str, comparison: LatentPeriodComparison) -> str:
    """Write output/results/latent_period_comparison.txt."""
    lines = [
        "Latent-period infectiousness comparison (SEIR model)",
        "",
        f"Peak infectious count, with latent infectiousness:    {comparison.peakInfectiousWithLatent:.2f}"
        f" (day {comparison.peakDayWithLatent})",
        f"Peak infectious count, without latent infectiousness: {comparison.peakInfectiousWithoutLatent:.2f}"
        f" (day {comparison.peakDayWithoutLatent})",
        f"Final recovered, with latent infectiousness:    {comparison.finalSizeWithLatent:.2f}",
        f"Final recovered, without latent infectiousness: {comparison.finalSizeWithoutLatent:.2f}",
    ]
    return write_lines(path, lines)
