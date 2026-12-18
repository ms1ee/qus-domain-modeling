"""Text and CSV report writers plus result consistency checks."""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Union

import numpy as np

logger = logging.getLogger(__name__)

PathLike = Union[str, Path]


def write_text(path: PathLike, lines: Sequence[str]) -> Path:
    """Write lines to a UTF-8 text file (parent directories are created)."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("Report written: %s", target)
    return target


def check_result_consistency(
    result: Mapping[str, Any], total: Optional[float] = None, tol: float = 1e-3
) -> List[str]:
    """Check arrays for equal length, finiteness, non-negativity and population sum.

    Args:
        result: simulation output containing any of S, E, I, R arrays.
        total: expected population size (checked against the sum of S, E, I, R).
        tol: absolute tolerance (relative for the total).

    Returns:
        list of issue descriptions (empty when consistent).
    """
    issues: List[str] = []
    states = [key for key in ("S", "E", "I", "R") if key in result]
    if not states:
        issues.append("no compartment arrays found")
    lengths = {len(np.asarray(result[key])) for key in states}
    if len(lengths) > 1:
        issues.append("compartment arrays have different lengths")
    for key in states:
        arr = np.asarray(result[key], dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key} contains non-finite values")
        elif arr.size and arr.min() < -tol:
            issues.append(f"{key} contains negative values (min {arr.min():.3g})")
    if total is not None and states and len(lengths) == 1:
        summed = sum(np.asarray(result[key], dtype=float) for key in states)
        deviation = float(np.max(np.abs(summed - total)))
        if deviation > tol * max(total, 1.0):
            issues.append(f"population not conserved (max deviation {deviation:.3g})")
    for issue in issues:
        logger.warning("Consistency check: %s", issue)
    return issues


def write_seir_summary(result: Mapping[str, Any], N: float, path: PathLike) -> Path:
    """Write a summary of the SEIR simulation."""
    infected = np.asarray(result["I"], dtype=float)
    time = np.asarray(result["time"], dtype=float)
    peak = int(np.argmax(infected))
    lines = [
        "SEIR model summary",
        "=" * 40,
        f"Total population N: {N:.0f}",
        f"Basic reproduction number R0: {result['R0_basic']:.4f}",
        f"Days simulated: {int(time[-1])}",
        f"Peak infectious: {infected[peak]:.2f} at day {int(time[peak])}",
        f"Final susceptible: {result['S'][-1]:.2f}",
        f"Final exposed: {result['E'][-1]:.2f}",
        f"Final infectious: {result['I'][-1]:.2f}",
        f"Final recovered: {result['R'][-1]:.2f}",
        f"Final size (fraction ever infected): {(N - result['S'][-1]) / N:.4f}",
    ]
    return write_text(path, lines)


def _relative_text(value: float, error: float) -> str:
    """Format 'value +- error (relative error x%)'."""
    if not math.isfinite(error) or value == 0:
        return f"{value:.6g} +- {error:.3g}"
    return f"{value:.6g} +- {error:.3g} (relative error {100 * error / abs(value):.2f}%)"


def write_parameter_estimation(
    sir_fit: Mapping[str, Any], seir_fit: Mapping[str, Any], path: PathLike
) -> Path:
    """Write fitted parameter values, standard errors and fit errors for SIR and SEIR."""
    lines = [
        "Parameter estimation results",
        "Fitted to Hubei Province COVID-19 data (I = active cases, R = recovered + deaths)",
        "Standard errors are approximate (Jacobian-based).",
        "",
    ]
    for fit in (sir_fit, seir_fit):
        lines.append(f"=== {fit['model']} model ===")
        lines.append(f"Total population used (N): {fit['N']:.0f}")
        for name in fit["parameter_names"]:
            value = fit["parameters"][name]
            error = fit["std_errors"][name]
            lines.append(f"{name} = {_relative_text(value, error)}")
        for key, value in fit["derived"].items():
            lines.append(f"{key} = {value:.4f}")
        lines.append(f"RMSE (I) = {fit['rmse']['I']:.4f}, RMSE (R) = {fit['rmse']['R']:.4f}")
        lines.append(f"MAE (I) = {fit['mae']['I']:.4f}, MAE (R) = {fit['mae']['R']:.4f}")
        lines.append(f"Optimiser: {fit['method']}, success = {fit['success']}, cost = {fit['cost']:.6g}")
        lines.append(f"Message: {fit['message']}")
        lines.append(f"Data points: {fit['n_points']}")
        lines.append("")
    return write_text(path, lines)


def write_model_comparison(
    comparison: Mapping[str, Mapping[str, Mapping[str, float]]], path: PathLike
) -> Path:
    """Write MSE / MAE / RMSE of each model for the I and R series."""
    lines = ["Model prediction accuracy comparison", "=" * 60]
    header = f"{'Model':<22}{'Series':<8}{'MSE':>16}{'MAE':>14}{'RMSE':>14}{'n':>6}"
    lines.append(header)
    for model, series in comparison.items():
        for name in ("I", "R"):
            m = series[name]
            lines.append(
                f"{model:<22}{name:<8}{m['MSE']:>16.6g}{m['MAE']:>14.6g}{m['RMSE']:>14.6g}{m['n']:>6d}"
            )
    best_I = min(comparison, key=lambda k: comparison[k]["I"]["MSE"])
    best_R = min(comparison, key=lambda k: comparison[k]["R"]["MSE"])
    lines.append("")
    lines.append(f"Best model for I by MSE: {best_I}")
    lines.append(f"Best model for R by MSE: {best_R}")
    return write_text(path, lines)


def write_latent_comparison(latent: Mapping[str, Mapping[str, float]], path: PathLike) -> Path:
    """Write the comparison of SEIR models with and without latent infectiousness."""
    lines = ["Latent-period infectiousness comparison (SEIR)", "=" * 60]
    for label in ("without", "with"):
        block = latent[label]
        lines.append(f"[{label} infectiousness during incubation]")
        lines.append(f"  latent infectiousness factor: {block['latent_infectiousness']}")
        lines.append(f"  peak infectious: {block['peak_I']:.2f} at day {block['peak_day']:.0f}")
        lines.append(f"  final size: {block['final_size']:.4f}")
        lines.append(f"  total infected: {block['total_infected']:.2f}")
        lines.append(f"  max exposed: {block['max_E']:.2f}")
        lines.append("")
    diff = latent["difference"]
    lines.append("[difference: with - without]")
    lines.append(f"  peak infectious: {diff['peak_I']:+.2f}")
    lines.append(f"  peak day: {diff['peak_day']:+.0f}")
    lines.append(f"  final size: {diff['final_size']:+.4f}")
    lines.append(f"  total infected: {diff['total_infected']:+.2f}")
    return write_text(path, lines)


def write_sensitivity_summary(
    indices: Mapping[str, Mapping[str, float]], relative_change: float, path: PathLike
) -> Path:
    """Write the normalised sensitivity indices of the SEIR model."""
    lines = [
        "SEIR sensitivity analysis summary",
        f"One-at-a-time perturbation of +/-{relative_change * 100:.0f}% around the base case.",
        "Index S = (dY/Y0) / (dp/p0); |S| near 1 means proportional response.",
        "",
    ]
    for param, values in indices.items():
        lines.append(f"parameter {param}:")
        for key, value in values.items():
            lines.append(f"  {key} = {value:+.4f}")
    if indices:
        most = max(indices, key=lambda p: abs(indices[p].get("S_peak_I", 0.0) or 0.0))
        lines.append("")
        lines.append(f"Most influential parameter on peak infections: {most}")
    return write_text(path, lines)


def write_analysis_summary(path: PathLike, sections: Mapping[str, Sequence[str]]) -> Path:
    """Write the overall analysis report built from named sections."""
    lines = ["Analysis summary", "=" * 60, ""]
    for title, body in sections.items():
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no content)"])
        lines.append("")
    return write_text(path, lines)
