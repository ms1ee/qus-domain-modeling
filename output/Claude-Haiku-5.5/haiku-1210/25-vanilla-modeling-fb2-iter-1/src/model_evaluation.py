"""Model evaluation: prediction error metrics, sensitivity analysis and latent-period comparison."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Sequence

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from project_config import DEFAULT_SEIR_CONFIG


@dataclass
class PredictionMetric:
    """MSE and MAE of one model's predictions."""

    modelName: str
    mse: float
    mae: float


def compute_mse_mae(observed: Sequence[float], predicted: Sequence[float]):
    """Return (MSE, MAE) over the overlapping part of two series."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    n = min(obs.size, pred.size)
    if n == 0:
        raise ValueError("no overlapping samples for metric computation")
    diff = obs[:n] - pred[:n]
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def compare_models(observed: Sequence[float],
                   predictions: Dict[str, Sequence[float]]) -> list:
    """Compute PredictionMetric for each named prediction series."""
    metrics = []
    for name, series in predictions.items():
        mse, mae = compute_mse_mae(observed, series)
        metrics.append(PredictionMetric(modelName=name, mse=mse, mae=mae))
    return metrics


def write_model_comparison(path, metrics: Iterable[PredictionMetric],
                           observed_name: str) -> Path:
    """Write the model comparison table and a conclusion to a text file."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    metrics = list(metrics)
    lines = [
        "MODEL PREDICTION COMPARISON",
        "=" * 60,
        f"Observed series: {observed_name}",
        "",
        f"{'Model':<10s}{'MSE':>22s}{'MAE':>18s}",
    ]
    for metric in metrics:
        lines.append(f"{metric.modelName:<10s}{metric.mse:>22.4f}{metric.mae:>18.4f}")
    if metrics:
        best = min(metrics, key=lambda m: m.mse)
        lines.append("")
        lines.append(f"Conclusion: {best.modelName} gives the smallest MSE ({best.mse:.4f}).")
    file_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return file_path


def summarize_epidemic(time, infectious, susceptible, population: float) -> Dict[str, float]:
    """Peak infectious count, peak day and final epidemic size."""
    t = np.asarray(time, dtype=float)
    i_arr = np.asarray(infectious, dtype=float)
    s_arr = np.asarray(susceptible, dtype=float)
    peak_index = int(np.argmax(i_arr))
    return {
        "peak_infectious": float(i_arr[peak_index]),
        "peak_day": float(t[peak_index]),
        "final_size": float(population - s_arr[-1]),
    }


def _merged_seir_config(base_config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if base_config is not None and not isinstance(base_config, dict):
        raise ValueError("base_config must be a dictionary or None")
    return {**DEFAULT_SEIR_CONFIG, **(base_config or {})}


def _evaluate_seir(cfg: Dict[str, Any]) -> Dict[str, float]:
    model = SEIRModel(cfg)
    result = model.run_simulation()
    metrics = summarize_epidemic(result["time"], result["I"], result["S"], model.N)
    metrics["R0_basic"] = float(result["R0_basic"])
    metrics["final_recovered"] = float(result["R"][-1])
    return metrics


def sensitivity_analysis(output_csv, summary_path,
                         base_config: Optional[Dict[str, Any]] = None,
                         perturbation_percent: float = 10.0,
                         parameters: Sequence[str] = ("beta", "sigma", "gamma", "r")) -> Dict[str, Any]:
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is decreased and increased by ``perturbation_percent``.
    The sensitivity index is (relative change of final size) / (relative change
    of the parameter), computed with central differences.
    """
    base = _merged_seir_config(base_config)
    p = float(perturbation_percent) / 100.0
    if not 0 < p < 1:
        raise ValueError("perturbation_percent must lie in (0, 100)")
    for name in parameters:
        if name not in base:
            raise ValueError(f"unknown parameter for sensitivity analysis: {name}")

    base_metrics = _evaluate_seir(base)
    rows = [{"parameter": "baseline", "perturbation_percent": 0.0,
             "value": np.nan, **base_metrics}]
    indices: Dict[str, float] = {}
    for name in parameters:
        final_sizes = {}
        for sign in (-1.0, 1.0):
            cfg = dict(base)
            cfg[name] = float(base[name]) * (1.0 + sign * p)
            metrics = _evaluate_seir(cfg)
            rows.append({"parameter": name, "perturbation_percent": sign * p * 100.0,
                         "value": cfg[name], **metrics})
            final_sizes[sign] = metrics["final_size"]
        base_final = base_metrics["final_size"]
        if base_final > 0 and float(base[name]) != 0.0:
            indices[name] = (final_sizes[1.0] - final_sizes[-1.0]) / base_final / (2.0 * p)
        else:
            indices[name] = float("nan")

    table = pd.DataFrame(rows)
    csv_path = Path(output_csv)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(csv_path, index=False)

    ranked = sorted(indices.items(),
                    key=lambda kv: -abs(kv[1]) if np.isfinite(kv[1]) else 0.0)
    lines = [
        "SENSITIVITY ANALYSIS SUMMARY (SEIR model)",
        "=" * 60,
        f"Perturbation: +/- {perturbation_percent:.1f}%",
        f"Baseline final epidemic size: {base_metrics['final_size']:.2f}",
        f"Baseline peak infectious: {base_metrics['peak_infectious']:.2f}",
        "",
        "Sensitivity indices (final size):",
    ]
    for name, value in ranked:
        lines.append(f"  {name:<8s} S = {value:+.4f}")
    if ranked and np.isfinite(ranked[0][1]):
        lines.append("")
        lines.append(f"Most influential parameter: {ranked[0][0]}")
    summary_file = Path(summary_path)
    summary_file.parent.mkdir(parents=True, exist_ok=True)
    summary_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"table": table, "indices": indices, "csv_path": csv_path,
            "summary_path": summary_file}


def latent_period_comparison(output_path,
                             base_config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Compare SEIR with and without infectiousness during the latent period."""
    cfg = _merged_seir_config(base_config)
    without = _evaluate_seir({**cfg, "infectious_in_latent_period": False})
    with_latent = _evaluate_seir({**cfg, "infectious_in_latent_period": True})

    model_off = SEIRModel({**cfg, "infectious_in_latent_period": False}).run_simulation()
    model_on = SEIRModel({**cfg, "infectious_in_latent_period": True}).run_simulation()
    mse, mae = compute_mse_mae(model_off["I"], model_on["I"])

    result = {"without_latent_infectiousness": without,
              "with_latent_infectiousness": with_latent,
              "I_curve_mse": mse, "I_curve_mae": mae}
    lines = [
        "LATENT PERIOD INFECTIOUSNESS COMPARISON (SEIR)",
        "=" * 60,
        f"{'Quantity':<22s}{'Without':>18s}{'With':>18s}",
    ]
    for key in ("peak_infectious", "peak_day", "final_size", "final_recovered"):
        lines.append(f"{key:<22s}{without[key]:>18.4f}{with_latent[key]:>18.4f}")
    lines += ["", f"I(t) curve MSE between variants: {mse:.4f}",
              f"I(t) curve MAE between variants: {mae:.4f}"]
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return result
