"""Sensitivity analysis, prediction error metrics and latent-period comparison."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from reporting import write_lines


@dataclass
class ModelEvaluation:
    """Prediction error metrics of one model."""

    model_name: str
    mean_squared_error: float
    mean_absolute_error: float


@dataclass
class LatentPeriodComparison:
    """Epidemic summary with or without infectiousness during the latent period."""

    includes_latent_infectiousness: bool
    peak_infectious: float
    peak_day: int
    final_recovered: float
    output_file_path: str = ""


def compute_error_metrics(observed, predicted) -> Tuple[float, float]:
    """Return (MSE, MAE) between observed and predicted series."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same length")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        raise ValueError("no finite observed/predicted pairs to compare")
    diff = pred[mask] - obs[mask]
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def evaluate_models(observed, predictions: Dict[str, Sequence[float]]) -> List[ModelEvaluation]:
    """Compute MSE and MAE for every named prediction series."""
    evaluations = []
    for name, predicted in predictions.items():
        mse, mae = compute_error_metrics(observed, predicted)
        evaluations.append(ModelEvaluation(name, mse, mae))
    return evaluations


def write_model_comparison(path, evaluations: Sequence[ModelEvaluation], notes: Sequence[str]) -> Path:
    """Write the prediction accuracy table and comparison conclusions."""
    lines = ["Model prediction accuracy (observed active cases I)", ""]
    lines.append(f"{'model':<22}{'MSE':>18}{'MAE':>18}")
    for item in evaluations:
        lines.append(
            f"{item.model_name:<22}{item.mean_squared_error:>18.4f}{item.mean_absolute_error:>18.4f}"
        )
    if evaluations:
        best = min(evaluations, key=lambda item: item.mean_squared_error)
        lines.append("")
        lines.append(f"Lowest MSE: {best.model_name}")
    lines.append("")
    lines.extend(notes)
    return write_lines(path, lines)


def run_seir(config: Dict) -> Dict[str, object]:
    """Convenience wrapper returning the SEIR simulation output."""
    return SEIRModel(config).run_simulation()


def _peak(series) -> Tuple[float, int]:
    index = int(np.argmax(series))
    return float(series[index]), index


def sensitivity_analysis(base_config: Dict, parameters: Sequence[str], perturbation: float) -> pd.DataFrame:
    """Perturb each parameter by +/- ``perturbation`` (relative) and record SEIR outputs.

    The returned table contains a baseline row plus two rows per parameter.
    ``elasticity`` is the relative change of the peak infectious count divided
    by the relative parameter change.
    """
    if not 0.0 < perturbation < 1.0:
        raise ValueError("perturbation must lie in (0, 1)")
    base_out = run_seir(base_config)
    base_peak, base_day = _peak(base_out["I"])
    records = [
        {
            "parameter": "baseline",
            "perturbation_ratio": 0.0,
            "parameter_value": float("nan"),
            "peak_infectious": base_peak,
            "peak_day": base_day,
            "final_recovered": float(base_out["R"][-1]),
            "basic_reproduction_number": float(base_out["R0_basic"]),
            "relative_peak_change": 0.0,
            "elasticity": 0.0,
        }
    ]
    for name in parameters:
        if name not in base_config:
            raise KeyError(f"parameter {name!r} not present in the configuration")
        base_value = float(base_config[name])
        for ratio in (-perturbation, perturbation):
            cfg = dict(base_config)
            cfg[name] = base_value * (1.0 + ratio)
            out = run_seir(cfg)
            peak, day = _peak(out["I"])
            relative = (peak - base_peak) / max(base_peak, 1e-12)
            records.append(
                {
                    "parameter": name,
                    "perturbation_ratio": ratio,
                    "parameter_value": cfg[name],
                    "peak_infectious": peak,
                    "peak_day": day,
                    "final_recovered": float(out["R"][-1]),
                    "basic_reproduction_number": float(out["R0_basic"]),
                    "relative_peak_change": relative,
                    "elasticity": relative / ratio,
                }
            )
    return pd.DataFrame(records)


def write_sensitivity_csv(table: pd.DataFrame, path) -> Path:
    """Save the sensitivity table as CSV."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(path, index=False, float_format="%.6g")
    return path


def write_sensitivity_summary(table: pd.DataFrame, path) -> Path:
    """Write a ranking of parameters by mean absolute elasticity."""
    perturbed = table[table["perturbation_ratio"] != 0.0].copy()
    lines = ["Sensitivity analysis of the SEIR model (peak infectious count)", ""]
    if perturbed.empty:
        lines.append("No perturbed runs available.")
        return write_lines(path, lines)
    perturbed["abs_elasticity"] = perturbed["elasticity"].abs()
    ranking = perturbed.groupby("parameter")["abs_elasticity"].mean().sort_values(ascending=False)
    lines.append("Mean |elasticity| of the peak infectious count (ranked):")
    for name, value in ranking.items():
        lines.append(f"  {name:<10s} {value:.4f}")
    lines.append(f"Most influential parameter: {ranking.index[0]}")
    lines.append("")
    lines.append("Individual perturbation results:")
    for _, row in perturbed.iterrows():
        lines.append(
            f"  {row['parameter']} x{1.0 + row['perturbation_ratio']:.2f}: "
            f"peak={row['peak_infectious']:.2f} (day {int(row['peak_day'])}), "
            f"relative change={row['relative_peak_change'] * 100:+.2f}%"
        )
    return write_lines(path, lines)


def latent_period_comparison(base_config: Dict, latent_infectiousness_with: float) -> List[LatentPeriodComparison]:
    """Compare SEIR outputs without and with infectiousness during the latent period."""
    results = []
    for includes, factor in ((False, 0.0), (True, float(latent_infectiousness_with))):
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = factor
        out = run_seir(cfg)
        peak, day = _peak(out["I"])
        results.append(
            LatentPeriodComparison(
                includes_latent_infectiousness=includes,
                peak_infectious=peak,
                peak_day=day,
                final_recovered=float(out["R"][-1]),
            )
        )
    return results


def write_latent_period_comparison(
    results: Sequence[LatentPeriodComparison], path, latent_infectiousness_with: float
) -> Path:
    """Write the latent-period comparison table."""
    lines = [
        "Latent period infectiousness comparison (SEIR model)",
        f"Relative infectiousness of exposed individuals when included: {latent_infectiousness_with}",
        "",
        f"{'includes_latent':<18}{'peak_infectious':>18}{'peak_day':>10}{'final_recovered':>18}",
    ]
    for item in results:
        item.output_file_path = str(path)
        lines.append(
            f"{str(item.includes_latent_infectiousness):<18}{item.peak_infectious:>18.2f}"
            f"{item.peak_day:>10d}{item.final_recovered:>18.2f}"
        )
    if len(results) == 2:
        without, with_latent = results
        lines.append("")
        lines.append(
            f"Peak change when latent infectiousness is included: "
            f"{(with_latent.peak_infectious - without.peak_infectious):+.2f} individuals"
        )
    return write_lines(path, lines)
