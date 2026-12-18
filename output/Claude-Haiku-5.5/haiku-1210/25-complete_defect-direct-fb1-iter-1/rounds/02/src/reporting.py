"""Text reports: SEIR summary and the overall analysis summary."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from model_evaluation import best_model_by


def _write(path, lines: list[str]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as exc:
        raise OSError(f"cannot write {path}: {exc}") from exc
    return path


def write_seir_summary(path, result: dict, population: float) -> Path:
    """Summary statistics of the standard SEIR simulation."""
    infected = result["I"]
    peak = int(np.argmax(infected))
    lines = [
        "SEIR model summary",
        "=" * 60,
        f"Population N = {population:.0f}",
        f"Basic reproduction number R0 = beta/gamma = {result['R0_basic']:.4f}",
        f"Peak infectious = {infected[peak]:.2f} at day {peak}",
        f"Final susceptible = {result['S'][-1]:.2f}",
        f"Final recovered = {result['R'][-1]:.2f}",
        f"Final epidemic size = {(population - result['S'][-1]) / population:.4f}",
    ]
    return _write(path, lines)


def write_analysis_summary(path, summary: dict) -> Path:
    """Brief analysis report covering fit, estimation, accuracy and comparisons."""
    lines = ["Analysis summary", "=" * 60, ""]

    lines.append("1. Model fit assessment")
    fits = summary.get("fits") or []
    if fits:
        for fit in fits:
            rmse = ", ".join(f"RMSE({k})={v:.2f}" for k, v in fit["rmse"].items())
            lines.append(f"  {fit['model']}: {rmse}, converged={fit['success']}")
    else:
        lines.append("  Real-data model fitting was not available.")
    lines.append("")

    lines.append("2. Parameter estimation results")
    if fits:
        for fit in fits:
            params = ", ".join(
                f"{k}={v:.5f}+/-{fit['errors'][k]:.5f}" for k, v in fit["parameters"].items()
            )
            lines.append(f"  {fit['model']}: {params}, R0={fit['R0']:.4f}")
    else:
        lines.append("  Not available.")
    lines.append("")

    lines.append("3. Prediction accuracy analysis")
    comparison = summary.get("comparison") or {}
    if comparison:
        for model, metrics in comparison.items():
            vals = ", ".join(f"{k}={v:.2f}" for k, v in metrics.items())
            lines.append(f"  {model}: {vals}")
    else:
        lines.append("  Not available.")
    lines.append("")

    lines.append("4. Sensitivity analysis results")
    sens_lines = summary.get("sensitivity_lines") or ["  Not available."]
    lines.extend(sens_lines)
    lines.append("")

    lines.append("5. Model comparison conclusions")
    if comparison:
        best_i = best_model_by(comparison, "I_MSE")
        best_r = best_model_by(comparison, "R_MSE")
        lines.append(f"  Best model for infectious counts (lowest I MSE): {best_i}")
        lines.append(f"  Best model for recovered counts (lowest R MSE): {best_r}")
    else:
        lines.append("  Not available.")
    lines.append("")

    lines.append("6. Isolation and spatial transmission results")
    iso = summary.get("isolation")
    if iso:
        lines.append(
            f"  Isolation: peak I {iso['peak_I_without']:.1f} (no isolation) -> "
            f"{iso['peak_I_with']:.1f} (with isolation), reduction {iso['reduction_pct']:.2f}%"
        )
    spatial = summary.get("spatial")
    if spatial:
        lines.append(
            f"  Spatial: peak I {spatial['peak_I_no_isolation']:.1f} (no isolation) -> "
            f"{spatial['peak_I_isolation']:.1f} (isolation), "
            f"final R {spatial['final_R_no_isolation']:.1f} -> {spatial['final_R_isolation']:.1f}"
        )
    if not iso and not spatial:
        lines.append("  Not available.")
    lines.append("")

    lines.append("7. Errors and warnings")
    errors = summary.get("errors") or []
    if errors:
        lines.extend(f"  - {msg}" for msg in errors)
    else:
        lines.append("  None.")
    lines.append("")
    return _write(path, lines)
