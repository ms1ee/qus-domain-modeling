"""Assembles the brief analysis summary (output/reports/analysis_summary.txt)."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, List, Mapping

import pandas as pd


def _section(title: str) -> List[str]:
    return ["", title, "-" * len(title)]


def _fmt(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "n/a"
    return "n/a" if math.isnan(number) else f"{number:.4g}"


def _fit_verdict(nrmse: Any) -> str:
    try:
        value = float(nrmse)
    except (TypeError, ValueError):
        return "not assessed"
    if math.isnan(value):
        return "not assessed"
    if value < 0.1:
        return "good fit"
    if value < 0.25:
        return "acceptable fit"
    return "poor fit"


def build_analysis_summary(context: Mapping[str, Any]) -> str:
    """Build the report text from the results collected by the main program."""
    lines: List[str] = [
        "Analysis summary: Markov chain infectious disease models and Brownian motion",
        "=" * 78,
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
    ]

    lines += _section("1. Model fit assessment")
    estimates = context.get("estimates") or []
    if not estimates:
        lines.append("No parameter estimation results were produced.")
    for est in estimates:
        lines.append(f"- {est['model']}: normalised RMSE of infectious curve = "
                     f"{_fmt(est.get('nrmse_I'))}; assessment: {_fit_verdict(est.get('nrmse_I'))}.")

    lines += _section("2. Parameter estimation results")
    for est in estimates:
        params = "; ".join(
            f"{name} = {value:.5f} (SE {est['standard_errors'][name]:.5f})"
            for name, value in est["parameters"].items())
        lines.append(f"- {est['model']}: {params}; R0 = {_fmt(est.get('R0'))}")

    lines += _section("3. Prediction accuracy analysis")
    comparison = context.get("comparison_df")
    if isinstance(comparison, pd.DataFrame) and not comparison.empty:
        lines.append(comparison.to_string(index=False, float_format=lambda x: f"{x:.4g}"))
    else:
        lines.append("No prediction comparison available.")
    if context.get("comparison_conclusion"):
        lines.append(context["comparison_conclusion"])

    lines += _section("4. Sensitivity analysis results")
    sens = context.get("sensitivity_lines") or ["Sensitivity analysis not available."]
    lines.extend(sens)

    lines += _section("5. Model comparison conclusions")
    lines.append(context.get("comparison_conclusion", "No conclusion available."))
    lines.append(context.get("seir_summary", ""))

    lines += _section("6. Isolation measures")
    lines.append(context.get("isolation_summary", "Isolation analysis not available."))

    lines += _section("7. Spatial Brownian transmission")
    lines.append(context.get("spatial_summary", "Spatial analysis not available."))

    lines += _section("8. Latent period infectiousness")
    lines.extend(context.get("latent_lines") or ["Latent period analysis not available."])

    lines += _section("9. Data validation and warnings")
    warnings = context.get("warnings") or []
    if warnings:
        lines.extend(f"- {w}" for w in warnings)
    else:
        lines.append("No data validation warnings.")
    lines.append("")
    return "\n".join(lines)


def write_analysis_summary(context: Mapping[str, Any], path) -> Path:
    """Write the analysis summary report to ``path``."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_analysis_summary(context), encoding="utf-8")
    return path
