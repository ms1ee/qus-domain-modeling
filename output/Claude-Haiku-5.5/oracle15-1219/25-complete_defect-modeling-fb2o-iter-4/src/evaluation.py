"""Model evaluation: prediction errors, sensitivity analysis and latent-period comparison."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Union

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel

PathLike = Union[str, Path]
SENSITIVE_PARAMETERS = ("beta", "sigma", "gamma")


# ----------------------------------------------------------------------
# Prediction error metrics
# ----------------------------------------------------------------------
def mse_mae(observed: Sequence[float], predicted: Sequence[float]) -> tuple:
    """Return (MSE, MAE) between two equally long sequences."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted series must be non-empty and equally long")
    diff = obs - pred
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def evaluate_predictions(
    observed: Mapping[str, Sequence[float]],
    predictions: Mapping[str, Mapping[str, Sequence[float]]],
) -> List[dict]:
    """Compute MSE and MAE for every model and every shared observed variable."""
    rows: List[dict] = []
    for model_name, series in predictions.items():
        for variable, values in observed.items():
            if variable not in series:
                continue
            mse, mae = mse_mae(values, series[variable])
            rows.append({"model": model_name, "variable": variable, "mse": mse, "mae": mae})
    return rows


def best_model(rows: Sequence[dict]) -> str:
    """Return the model with the smallest average MAE across variables."""
    averages: Dict[str, List[float]] = {}
    for row in rows:
        averages.setdefault(row["model"], []).append(row["mae"])
    if not averages:
        return "none"
    return min(averages, key=lambda name: float(np.mean(averages[name])))


def write_model_comparison(path: PathLike, rows: Sequence[dict], n_days: int) -> Path:
    """Write the prediction-accuracy comparison table."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Model prediction accuracy comparison",
        f"Number of days compared: {n_days}",
        "",
        f"{'model':<10}{'variable':<10}{'MSE':>22}{'MAE':>22}",
    ]
    for row in rows:
        lines.append(
            f"{row['model']:<10}{row['variable']:<10}{row['mse']:>22.6e}{row['mae']:>22.6e}"
        )
    lines.append("")
    lines.append(f"Best model (lowest mean MAE): {best_model(rows)}")
    file_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return file_path


# ----------------------------------------------------------------------
# Sensitivity analysis
# ----------------------------------------------------------------------
def seir_metrics(result: Mapping[str, np.ndarray], population: float) -> dict:
    """Summary metrics of an SEIR simulation."""
    infectious = np.asarray(result["I"], dtype=float)
    return {
        "peak_exposed": float(np.max(result["E"])),
        "peak_infectious": float(np.max(infectious)),
        "peak_day": float(np.argmax(infectious)),
        "total_infected": float(population - result["S"][-1]),
        "final_recovered": float(result["R"][-1]),
    }


def run_sensitivity_analysis(
    base_config: Mapping,
    variation_percents: Sequence[float],
    parameters: Sequence[str],
    csv_path: PathLike,
) -> pd.DataFrame:
    """Vary each SEIR parameter by the given percentages and record outcome metrics.

    Returns:
        DataFrame that is also saved to ``csv_path``.
    """
    unknown = [p for p in parameters if p not in SENSITIVE_PARAMETERS]
    if unknown:
        raise ValueError(f"unsupported sensitivity parameters: {unknown}")
    cfg = {**SEIRModel.DEFAULTS, **dict(base_config)}
    population = float(cfg["N"])

    rows = []
    base_result = SEIRModel(cfg).run_simulation()
    rows.append(
        {"parameter": "none", "variation_percent": 0.0, "parameter_value": float("nan"),
         **seir_metrics(base_result, population)}
    )
    for name in parameters:
        base_value = float(cfg[name])
        for pct in variation_percents:
            value = base_value * (1.0 + float(pct) / 100.0)
            varied = {**cfg, name: value}
            result = SEIRModel(varied).run_simulation()
            rows.append(
                {"parameter": name, "variation_percent": float(pct), "parameter_value": value,
                 **seir_metrics(result, population)}
            )
    frame = pd.DataFrame(rows)
    file_path = Path(csv_path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(file_path, index=False)
    return frame


def summarize_sensitivity(frame: pd.DataFrame) -> List[str]:
    """Elasticity-based summary: relative output change per relative parameter change."""
    base_rows = frame[frame["parameter"] == "none"]
    if base_rows.empty:
        return ["no baseline row available"]
    base = base_rows.iloc[0]
    lines: List[str] = []
    metrics = ("peak_infectious", "total_infected", "final_recovered")
    for name in [p for p in frame["parameter"].unique() if p != "none"]:
        sub = frame[frame["parameter"] == name].sort_values("variation_percent")
        lo, hi = sub.iloc[0], sub.iloc[-1]
        rel_param = (hi["variation_percent"] - lo["variation_percent"]) / 100.0
        parts = []
        for metric in metrics:
            base_value = float(base[metric])
            if base_value == 0.0 or rel_param == 0.0:
                elasticity = float("nan")
            else:
                rel_output = (float(hi[metric]) - float(lo[metric])) / base_value
                elasticity = rel_output / rel_param
            parts.append(f"{metric}={elasticity:.4f}")
        lines.append(f"{name}: elasticity " + ", ".join(parts))
    if lines:
        lines.append("Interpretation: larger absolute elasticity means stronger influence on the outcome.")
    return lines


def write_sensitivity_summary(path: PathLike, frame: pd.DataFrame) -> Path:
    """Write the sensitivity summary text file."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Sensitivity analysis summary (SEIR)", "=" * 40]
    lines.extend(summarize_sensitivity(frame))
    file_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return file_path


# ----------------------------------------------------------------------
# Latent-period infectiousness comparison
# ----------------------------------------------------------------------
def compare_latent_infectiousness(base_config: Mapping, latent_factor: float = 1.0) -> dict:
    """Compare SEIR outcomes without and with infectiousness during incubation."""
    cfg = {**SEIRModel.DEFAULTS, **dict(base_config)}
    population = float(cfg["N"])
    without_model = SEIRModel({**cfg, "latent_infectivity": 0.0})
    with_model = SEIRModel({**cfg, "latent_infectivity": float(latent_factor)})
    without_result = without_model.run_simulation()
    with_result = with_model.run_simulation()
    return {
        "without_latent_infectiousness": {
            **seir_metrics(without_result, population),
            "R0_basic": without_result["R0_basic"],
        },
        "with_latent_infectiousness": {
            **seir_metrics(with_result, population),
            "R0_basic": with_result["R0_basic"],
        },
    }


def write_latent_comparison(path: PathLike, comparison: Mapping[str, Mapping[str, float]]) -> Path:
    """Write the latent-period comparison file."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Infectiousness during the incubation period: model comparison", "=" * 60]
    keys = list(next(iter(comparison.values())).keys())
    for key in keys:
        without = comparison["without_latent_infectiousness"][key]
        with_latent = comparison["with_latent_infectiousness"][key]
        lines.append(
            f"{key:<18} without={without:>16.6f}  with={with_latent:>16.6f}  "
            f"difference={with_latent - without:>16.6f}"
        )
    file_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return file_path
