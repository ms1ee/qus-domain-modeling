"""Text report generation for parameter estimation, SEIR summaries and the final analysis."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np

from parameter_estimation import EstimationResult


def write_lines(path: Path | str, lines: Sequence[str]) -> Path:
    """Write text lines to ``path`` (UTF-8), creating parent directories."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def write_parameter_estimation(path: Path | str, estimates: Sequence[EstimationResult],
                               population: float, n_points: int) -> Path:
    """Write fitted parameters, standard errors, RMSE and convergence status."""
    lines = [
        "Parameter estimation results (least squares on Hubei COVID-19 data)",
        f"Population N = {population:.0f}; observations = {n_points} days",
        "Residuals are scaled by the maximum observed value; RMSE is in individuals.",
        "",
    ]
    for est in estimates:
        lines.append(f"Model: {est.model}")
        lines.append(f"  converged: {est.converged} ({est.message})")
        for name, value in est.parameters.items():
            se = est.standard_errors.get(name, float("nan"))
            lines.append(f"  {name} = {value:.6g} +/- {se:.3g}")
        if "beta" in est.parameters and "gamma" in est.parameters:
            lines.append(f"  R0 = beta/gamma = {est.parameters['beta'] / est.parameters['gamma']:.4f}")
        lines.append(f"  RMSE (I and R combined) = {est.rmse:.4f}")
        lines.append("")
    return write_lines(path, lines)


def write_seir_summary(path: Path | str, params: dict, result: dict) -> Path:
    """Write a summary of the SEIR simulation: parameters and key outcomes."""
    infectious = np.asarray(result["I"])
    peak_day = int(np.argmax(infectious))
    total = np.asarray(result["S"]) + np.asarray(result["E"]) + infectious + np.asarray(result["R"])
    lines = [
        "SEIR model summary",
        "",
        "Parameters:",
    ]
    for key in ("N", "beta", "sigma", "gamma", "latent_infectiousness", "days", "dt"):
        if key in params:
            lines.append(f"  {key} = {params[key]}")
    lines.extend([
        "",
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"Peak infectious = {infectious[peak_day]:.4f} on day {peak_day}",
        f"Final recovered = {result['R'][-1]:.4f}",
        f"Final susceptible = {result['S'][-1]:.4f}",
        f"Maximum deviation of S+E+I+R from N = {np.max(np.abs(total - params.get('N', total[0]))):.3e}",
    ])
    return write_lines(path, lines)


def write_analysis_summary(path: Path | str,
                           sections: Sequence[tuple[str, Sequence[str]]]) -> Path:
    """Write the final analysis report composed of titled sections."""
    lines = ["Analysis summary: Markov chain / Brownian motion infectious disease models", ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    return write_lines(path, lines)
