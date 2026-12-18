"""Analysis summary report generation (PRD 2.6)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence

from model_evaluation import ModelEvaluation, best_model
from parameter_estimation import EstimationResult


def _section(lines: List[str], title: str) -> None:
    """Append a section heading."""
    lines.append("")
    lines.append(title)
    lines.append("-" * len(title))


def _fit_verdict(rmse: float) -> str:
    """Qualitative label for a scaled RMSE."""
    if rmse < 0.05:
        return "good fit"
    if rmse < 0.15:
        return "moderate fit"
    return "poor fit"


def write_analysis_summary(
    path,
    *,
    estimation: Optional[Mapping[str, EstimationResult]] = None,
    evaluations: Optional[Sequence[ModelEvaluation]] = None,
    sensitivity_lines: Optional[Sequence[str]] = None,
    isolation: Optional[Mapping[str, float]] = None,
    spatial: Optional[Mapping[str, float]] = None,
    latent: Optional[Mapping[str, Mapping[str, float]]] = None,
    data_notes: Optional[Sequence[str]] = None,
) -> Path:
    """Write the analysis summary text file and return its path.

    Sections that have no data are reported as "not available".
    """
    lines: List[str] = [
        "Analysis summary: Markov chain infectious disease models with Brownian motion",
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
    ]

    _section(lines, "1. Model fit assessment")
    if estimation:
        for name, result in estimation.items():
            lines.append(
                f"{name}: scaled RMSE={result.rmse:.4g} ({_fit_verdict(result.rmse)}), "
                f"converged={result.success}"
            )
    else:
        lines.append("not available")

    _section(lines, "2. Parameter estimation results")
    if estimation:
        for name, result in estimation.items():
            for parameter in result.parameters:
                lines.append(
                    f"{name}: {parameter.name} = {parameter.value:.6g} "
                    f"(standard error {parameter.standard_error:.4g})"
                )
    else:
        lines.append("not available")

    _section(lines, "3. Prediction accuracy analysis")
    if evaluations:
        for item in evaluations:
            lines.append(f"{item.model_name}: MSE={item.mse:.6g}, MAE={item.mae:.6g}")
    else:
        lines.append("not available")

    _section(lines, "4. Sensitivity analysis results")
    if sensitivity_lines:
        lines.extend(sensitivity_lines)
    else:
        lines.append("not available")

    _section(lines, "5. Isolation effect (seven-state SEIR)")
    if isolation:
        for key, value in isolation.items():
            lines.append(f"{key}: {value:.6g}")
    else:
        lines.append("not available")

    _section(lines, "6. Spatial Brownian simulation")
    if spatial:
        for key, value in spatial.items():
            lines.append(f"{key}: {value:.6g}")
    else:
        lines.append("not available")

    _section(lines, "7. Latent-period infectiousness")
    if latent:
        for label, metrics in latent.items():
            lines.append(
                f"{label}: peak infectious={metrics.get('peak_infectious', float('nan')):.6g}, "
                f"final recovered={metrics.get('final_recovered', float('nan')):.6g}"
            )
    else:
        lines.append("not available")

    _section(lines, "8. Model comparison conclusions")
    if evaluations:
        winner = best_model(evaluations)
        lines.append(
            f"Lowest MSE: {winner.model_name} (MSE={winner.mse:.6g}, MAE={winner.mae:.6g})."
        )
    else:
        lines.append("No model comparison available.")
    if isolation:
        reduction = isolation.get("peak_reduction_percent")
        if reduction is not None:
            lines.append(
                f"Isolation reduces the infectious peak by {reduction:.2f}% in the seven-state model."
            )
    if spatial:
        reduction = spatial.get("peak_reduction_percent")
        if reduction is not None:
            lines.append(
                f"Isolation strategies reduce the spatial infectious peak by {reduction:.2f}%."
            )
    if data_notes:
        _section(lines, "9. Data quality notes")
        lines.extend(data_notes)

    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return file_path
