"""Prediction error, sensitivity analysis and latent-period comparison."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)

# Parameters varied in the local sensitivity analysis.
SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


@dataclass
class PredictionError:
    """Mean squared error and mean absolute error of one model's prediction."""

    model: str
    mse: float
    mae: float


def compute_prediction_error(observed, predicted, model: str = "") -> PredictionError:
    """Compute MSE and MAE over the days where both series are finite."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape}, predicted {pred.shape}")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        raise ValueError("no finite pairs available for error computation")
    diff = pred[mask] - obs[mask]
    return PredictionError(model=model,
                           mse=float(np.mean(diff ** 2)),
                           mae=float(np.mean(np.abs(diff))))


def write_model_comparison(errors: list[PredictionError], path, observed_label: str,
                           notes: list[str]) -> Path:
    """Write the MSE/MAE table, the best model and free-text notes."""
    lines = [
        "Model comparison: prediction accuracy",
        f"Observed series: {observed_label}",
        "",
        f"{'Model':<10s}{'MSE':>18s}{'MAE':>18s}",
    ]
    for err in errors:
        lines.append(f"{err.model:<10s}{err.mse:>18.4f}{err.mae:>18.4f}")
    if errors:
        best = min(errors, key=lambda e: e.mse)
        lines += ["", f"Best model by MSE: {best.model}"]
    lines += ["", "Notes:"] + [f"  - {note}" for note in notes]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def seir_metrics(result: dict, population: float) -> dict:
    """Summary metrics of an SEIR run: peak infection, final size and R0."""
    infected = np.asarray(result["I"], dtype=float)
    peak_idx = int(np.argmax(infected))
    return {
        "peak_I": float(infected[peak_idx]),
        "peak_day": float(result["time"][peak_idx]),
        "final_size": float((population - result["S"][-1]) / population),
        "final_R": float(result["R"][-1]),
        "R0_basic": float(result["R0_basic"]),
    }


def _seir_metrics_for(config: dict) -> dict:
    """Run an SEIR model with the given configuration and return its metrics."""
    model = SEIRModel(config)
    return seir_metrics(model.run_simulation(), model.N)


def run_sensitivity_analysis(base_config: dict, variation: float = 0.2,
                             csv_path=None, summary_path=None):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter in SENSITIVITY_PARAMETERS is scaled by factors
    1 -/+ variation (and half of it). Returns (DataFrame, indices), where
    indices[parameter][metric] is the normalised sensitivity index
    (relative change of the output divided by relative change of the input,
    central difference between the extreme factors).
    """
    if not 0.0 < variation < 1.0:
        raise ValueError("variation must lie in (0, 1)")
    base = dict(base_config)
    nominal = _seir_metrics_for(base)
    factors = [1.0 - variation, 1.0 - variation / 2.0, 1.0,
               1.0 + variation / 2.0, 1.0 + variation]
    rows = []
    for name in SENSITIVITY_PARAMETERS:
        nominal_value = float(base[name])
        for factor in factors:
            cfg = dict(base)
            cfg[name] = nominal_value * factor
            try:
                metrics = _seir_metrics_for(cfg)
            except ValueError as exc:
                logger.warning("sensitivity run skipped for %s x%.2f: %s", name, factor, exc)
                continue
            rows.append({"parameter": name, "factor": round(factor, 4),
                         "value": cfg[name], **metrics})
    df = pd.DataFrame(rows)

    indices: dict = {}
    for name in SENSITIVITY_PARAMETERS:
        sub = df[df["parameter"] == name].sort_values("factor") if not df.empty else df
        indices[name] = {}
        if len(sub) < 2:
            for metric in ("peak_I", "final_size"):
                indices[name][metric] = float("nan")
            continue
        low, high = sub.iloc[0], sub.iloc[-1]
        p_rel = (high["value"] - low["value"]) / float(base[name])
        for metric in ("peak_I", "final_size"):
            y0 = nominal[metric]
            y_rel = (high[metric] - low[metric]) / y0 if y0 else float("nan")
            indices[name][metric] = (y_rel / p_rel) if p_rel else float("nan")

    if csv_path is not None:
        csv_file = Path(csv_path)
        csv_file.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(csv_file, index=False, float_format="%.6f")

    if summary_path is not None:
        lines = [
            "Sensitivity analysis of the SEIR model",
            f"Variation range: +/-{variation * 100:.0f}% (one parameter at a time)",
            f"Nominal peak infectious: {nominal['peak_I']:.2f} on day {nominal['peak_day']:.0f}",
            f"Nominal final attack rate: {nominal['final_size']:.4f}",
            f"Nominal R0: {nominal['R0_basic']:.4f}",
            "",
            "Normalised sensitivity indices (dlnY / dlnP):",
            f"{'parameter':<10s}{'peak_I':>12s}{'final_size':>14s}",
        ]
        for name in SENSITIVITY_PARAMETERS:
            lines.append(f"{name:<10s}{indices[name]['peak_I']:>12.4f}"
                         f"{indices[name]['final_size']:>14.4f}")
        summary_file = Path(summary_path)
        summary_file.parent.mkdir(parents=True, exist_ok=True)
        summary_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return df, indices


def compare_latent_infectiousness(base_config: dict, epsilon: float = 0.5,
                                  output_path=None) -> dict:
    """Compare SEIR with no infectiousness in the latent period against one with it."""
    scenarios = {
        "no_latent_infectiousness": 0.0,
        "latent_infectious": float(epsilon),
    }
    outcome = {}
    for label, eps in scenarios.items():
        metrics = _seir_metrics_for({**base_config, "epsilon": eps})
        metrics["epsilon"] = eps
        metrics["infectious_during_latent"] = eps > 0
        outcome[label] = metrics
    if output_path is not None:
        lines = ["Latent-period infectiousness comparison (SEIR)", ""]
        header = f"{'scenario':<28s}{'epsilon':>9s}{'peak_I':>12s}{'peak_day':>10s}{'final_size':>12s}{'R0':>10s}"
        lines.append(header)
        for label, m in outcome.items():
            lines.append(f"{label:<28s}{m['epsilon']:>9.3f}{m['peak_I']:>12.2f}"
                         f"{m['peak_day']:>10.0f}{m['final_size']:>12.4f}{m['R0_basic']:>10.3f}")
        base_m = outcome["no_latent_infectiousness"]
        lat_m = outcome["latent_infectious"]
        lines += [
            "",
            f"Change in peak infectious when latent individuals are infectious: "
            f"{lat_m['peak_I'] - base_m['peak_I']:+.2f}",
            f"Change in final attack rate: {lat_m['final_size'] - base_m['final_size']:+.4f}",
            f"Change in R0: {lat_m['R0_basic'] - base_m['R0_basic']:+.4f}",
        ]
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return outcome
