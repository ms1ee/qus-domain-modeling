"""Prediction error metrics, model comparison and latent-period study (PRD 2.5)."""

import numpy as np

from config import DEFAULT_CONFIG
from data_management import write_text_mirrored
from models._common import merge_config
from models.seir_model import SEIRModel


def error_metrics(observed, predicted):
    """Mean squared error and mean absolute error of a prediction."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: {obs.shape} vs {pred.shape}")
    diff = pred - obs
    return {"MSE": float(np.mean(diff ** 2)), "MAE": float(np.mean(np.abs(diff)))}


def compare_models(observations, results):
    """Compare fitted models with observations and a persistence baseline.

    Returns a list of rows with keys: model, variable, MSE, MAE.
    """
    rows = []
    for name, res in results.items():
        sim = res["simulation"]
        for variable in ("I", "R"):
            if variable in sim and variable in observations:
                metrics = error_metrics(observations[variable], sim[variable])
                rows.append({"model": name, "variable": variable, **metrics})
    observed_i = np.asarray(observations["I"], dtype=float)
    persistence = np.concatenate(([observed_i[0]], observed_i[:-1]))
    rows.append({"model": "Persistence baseline", "variable": "I",
                 **error_metrics(observed_i, persistence)})
    return rows


def best_model(rows, variable="I"):
    """Name of the model with the lowest MSE for ``variable``."""
    candidates = [row for row in rows if row["variable"] == variable]
    if not candidates:
        return None
    return min(candidates, key=lambda row: row["MSE"])["model"]


def write_model_comparison(rows, best, paths):
    """Write the comparison table to the given paths and return its text."""
    lines = [
        "Model comparison (in-sample prediction error vs observed data)",
        "=" * 64,
        f"{'model':<22}{'variable':<10}{'MSE':>20}{'MAE':>20}",
    ]
    for row in rows:
        lines.append(f"{row['model']:<22}{row['variable']:<10}"
                     f"{row['MSE']:>20.4f}{row['MAE']:>20.4f}")
    lines.append("")
    lines.append(f"Best model by MSE on active infections (I): {best}")
    text = "\n".join(lines) + "\n"
    write_text_mirrored(text, paths)
    return text


def latent_period_comparison(base_config=None, infectivity_values=None):
    """Compare SEIR runs with different infectiousness during the latent period.

    ``infectivity_values`` are the factors applied to E in the force of
    infection (0 = not infectious, 1 = as infectious as I).
    """
    cfg = merge_config(DEFAULT_CONFIG["seir"], base_config)
    values = infectivity_values or DEFAULT_CONFIG["latent_comparison"]["infectivity_values"]
    rows = []
    for value in values:
        trial = dict(cfg)
        trial["latent_infectivity"] = float(value)
        model = SEIRModel(trial)
        result = model.run_simulation()
        infected = result["I"]
        peak = int(np.argmax(infected))
        label = ("without latent infectiousness" if float(value) == 0.0
                 else f"latent infectiousness factor {float(value):g}")
        rows.append({
            "label": label,
            "latent_infectivity": float(value),
            "peak_I": float(infected[peak]),
            "peak_day": float(result["time"][peak]),
            "final_attack_rate": float(1.0 - result["S"][-1] / model.N),
            "R0_basic": result["R0_basic"],
        })
    if rows:
        base_peak = rows[0]["peak_I"]
        base_attack = rows[0]["final_attack_rate"]
        for row in rows:
            row["peak_I_change_pct"] = (
                100.0 * (row["peak_I"] - base_peak) / base_peak
                if base_peak else float("nan"))
            row["attack_change_pct"] = (
                100.0 * (row["final_attack_rate"] - base_attack) / base_attack
                if base_attack else float("nan"))
    return rows


def write_latent_period_comparison(rows, paths):
    """Write the latent-period comparison and return its text."""
    lines = [
        "Latent period infectiousness comparison (SEIR model)",
        "=" * 64,
    ]
    for row in rows:
        lines.append(f"Scenario: {row['label']}")
        lines.append(f"  Peak infectious count: {row['peak_I']:.2f} "
                     f"(day {row['peak_day']:.0f})")
        lines.append(f"  Final attack rate: {row['final_attack_rate']:.4f}")
        lines.append(f"  Change in peak vs baseline: {row['peak_I_change_pct']:.2f}%")
        lines.append(f"  Change in attack rate vs baseline: {row['attack_change_pct']:.2f}%")
        lines.append("")
    text = "\n".join(lines) + "\n"
    write_text_mirrored(text, paths)
    return text
