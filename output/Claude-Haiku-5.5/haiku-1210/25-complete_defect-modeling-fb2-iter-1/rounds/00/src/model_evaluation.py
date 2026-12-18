"""Model evaluation: error metrics, sensitivity analysis and latent-period comparison (PRD 2.5)."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from reporting import write_lines

logger = logging.getLogger(__name__)

SENSITIVITY_FACTORS = (-0.2, -0.1, 0.0, 0.1, 0.2)


def mean_squared_error(observed, predicted) -> float:
    """Mean squared error between two equally long arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted must be non-empty arrays of equal shape")
    return float(np.mean((obs - pred) ** 2))


def mean_absolute_error(observed, predicted) -> float:
    """Mean absolute error between two equally long arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted must be non-empty arrays of equal shape")
    return float(np.mean(np.abs(obs - pred)))


def compare_models(observed_I, observed_R, predictions: dict) -> list:
    """Compute MSE and MAE for each model's I and R predictions.

    Args:
        predictions: mapping model name -> (predicted_I, predicted_R).

    Returns:
        List of row dicts, one per model.
    """
    rows = []
    for name, (pred_I, pred_R) in predictions.items():
        mse_I = mean_squared_error(observed_I, pred_I)
        mae_I = mean_absolute_error(observed_I, pred_I)
        mse_R = mean_squared_error(observed_R, pred_R)
        mae_R = mean_absolute_error(observed_R, pred_R)
        rows.append(
            {
                "model": name,
                "MSE_I": mse_I,
                "MAE_I": mae_I,
                "MSE_R": mse_R,
                "MAE_R": mae_R,
                "MSE_total": (mse_I + mse_R) / 2.0,
                "MAE_total": (mae_I + mae_R) / 2.0,
            }
        )
    return rows


def write_model_comparison(rows, path) -> str:
    """Write the accuracy table and return the conclusion sentence."""
    if not rows:
        raise ValueError("no model rows to compare")
    best = min(rows, key=lambda row: row["MSE_total"])
    conclusion = (
        f"Conclusion: {best['model']} has the smallest total MSE "
        f"({best['MSE_total']:.4f}) and is the most accurate of the compared models."
    )
    lines = [
        "Model prediction accuracy (in-sample, against Hubei data)",
        "",
        f"{'model':<10}{'MSE_I':>16}{'MAE_I':>14}{'MSE_R':>16}{'MAE_R':>14}"
        f"{'MSE_total':>16}{'MAE_total':>14}",
    ]
    for row in rows:
        lines.append(
            f"{row['model']:<10}{row['MSE_I']:>16.4f}{row['MAE_I']:>14.4f}"
            f"{row['MSE_R']:>16.4f}{row['MAE_R']:>14.4f}"
            f"{row['MSE_total']:>16.4f}{row['MAE_total']:>14.4f}"
        )
    lines.append("")
    lines.append(conclusion)
    write_lines(Path(path), lines)
    return conclusion


def summarize_epidemic(result: dict, population: float) -> dict:
    """Peak infectious count and day, final removed and total infected for an SEIR run."""
    infected = np.asarray(result["I"], dtype=float)
    peak_day = int(np.argmax(infected))
    return {
        "peak_I": float(infected[peak_day]),
        "peak_day": peak_day,
        "final_R": float(result["R"][-1]),
        "total_infected": float(population - result["S"][-1]),
    }


def _elasticity(frame: pd.DataFrame, parameter: str, column: str) -> float:
    """Normalised sensitivity: relative change of output per relative change of parameter."""
    subset = frame[frame["parameter"] == parameter]
    base = subset[np.isclose(subset["variation"], 0.0)][column].iloc[0]
    plus = subset[np.isclose(subset["variation"], 0.2)][column].iloc[0]
    minus = subset[np.isclose(subset["variation"], -0.2)][column].iloc[0]
    if base == 0:
        return float("nan")
    return float(((plus - minus) / base) / 0.4)


def run_sensitivity_analysis(base_config: dict, parameters, csv_path, summary_path):
    """Vary each parameter by -20%..+20% and record epidemic outcomes.

    Writes the full table to ``csv_path`` and a short text summary to ``summary_path``.

    Returns:
        (DataFrame, list of summary lines)
    """
    rows = []
    for name in parameters:
        for factor in SENSITIVITY_FACTORS:
            cfg = dict(base_config)
            cfg[name] = float(base_config[name]) * (1.0 + factor)
            model = SEIRModel(cfg)
            result = model.run_simulation()
            summary = summarize_epidemic(result, model.N)
            rows.append(
                {
                    "parameter": name,
                    "variation": factor,
                    "value": cfg[name],
                    "R0_basic": result["R0_basic"],
                    **summary,
                }
            )
    frame = pd.DataFrame(rows)
    Path(csv_path).parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(csv_path, index=False)

    lines = [
        "Sensitivity analysis (SEIR model)",
        f"Base scenario: {', '.join(f'{k}={base_config[k]}' for k in parameters)}",
        "Variations: -20%, -10%, 0%, +10%, +20% of each base value (one at a time)",
        "Elasticity = (relative change of output) / (relative change of parameter), "
        "using -20% and +20%",
        "",
    ]
    for name in parameters:
        peak_elasticity = _elasticity(frame, name, "peak_I")
        final_elasticity = _elasticity(frame, name, "final_R")
        magnitude = "high" if abs(peak_elasticity) > 1.0 else (
            "moderate" if abs(peak_elasticity) > 0.3 else "low")
        lines.append(
            f"{name}: elasticity of peak infectious = {peak_elasticity:.3f}, "
            f"elasticity of final removed = {final_elasticity:.3f} ({magnitude} sensitivity)"
        )
    write_lines(Path(summary_path), lines)
    logger.info("Sensitivity analysis written to %s", csv_path)
    return frame, lines


def compare_latent_infectiousness(base_config: dict, output_path, infectivities=(0.0, 1.0)):
    """Compare SEIR outcomes with and without infectiousness during incubation.

    Returns:
        List of row dicts, one per infectivity value.
    """
    rows = []
    population = None
    for value in infectivities:
        cfg = dict(base_config)
        cfg["latent_infectivity"] = float(value)
        model = SEIRModel(cfg)
        population = model.N
        result = model.run_simulation()
        rows.append(
            {
                "latent_infectivity": float(value),
                "R0_basic": result["R0_basic"],
                **summarize_epidemic(result, population),
            }
        )

    without, with_latent = rows[0], rows[-1]
    def _change(key):
        base = without[key]
        return (with_latent[key] - base) / base * 100.0 if base else float("nan")

    lines = [
        "Latent-period infectiousness comparison (SEIR model)",
        f"Base scenario: {', '.join(f'{k}={base_config[k]}' for k in ('N', 'beta', 'sigma', 'gamma', 'I0') if k in base_config)}",
        "",
        f"{'infectivity':>12}{'peak_I':>14}{'peak_day':>10}{'final_R':>14}{'total_infected':>16}",
    ]
    for row in rows:
        lines.append(
            f"{row['latent_infectivity']:>12.2f}{row['peak_I']:>14.2f}{row['peak_day']:>10d}"
            f"{row['final_R']:>14.2f}{row['total_infected']:>16.2f}"
        )
    lines.append("")
    lines.append(
        f"Relative change when exposed individuals are infectious: peak_I "
        f"{_change('peak_I'):+.2f}%, total_infected {_change('total_infected'):+.2f}%, "
        f"peak_day {with_latent['peak_day'] - without['peak_day']:+d} days."
    )
    lines.append(
        "Interpretation: infectiousness during the incubation period shifts the epidemic "
        "earlier and increases its size, so ignoring it underestimates transmission."
    )
    write_lines(Path(output_path), lines)
    return rows
