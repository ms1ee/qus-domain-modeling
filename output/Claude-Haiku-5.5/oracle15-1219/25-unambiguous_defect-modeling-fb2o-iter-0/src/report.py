"""Analysis summary report generation."""

from __future__ import annotations

import os
from datetime import datetime
from typing import Dict, List

from parameter_estimation import _fmt


def _section(lines: List[str], title: str) -> None:
    """Append a section heading."""
    lines.append("")
    lines.append(title)
    lines.append("-" * len(title))


def write_analysis_summary(path: str, context: Dict) -> str:
    """Write output/reports/analysis_summary.txt.

    Args:
        path: destination file.
        context: results gathered by the main program. Recognised keys:
            "real_data_loaded" (bool), "estimates" (dict from
            estimate_parameters), "comparison" (rows from compare_models),
            "sensitivity_ranking" (list of (name, value)),
            "latent_rows" (rows), "spatial" (dict), "isolation" (dict),
            "seir" (dict), "validation" (list of str).

    Returns:
        the path written.
    """
    lines: List[str] = ["Analysis summary", "=" * 60,
                        f"Generated: {datetime.now().isoformat(timespec='seconds')}"]

    _section(lines, "1. Model fit assessment")
    estimates = context.get("estimates")
    if not context.get("real_data_loaded") or not estimates:
        lines.append("Real data was not available; no fit assessment made.")
    else:
        for name, res in estimates.items():
            i_metric = res["metrics"]["I"]
            r_metric = res["metrics"]["R"]
            lines.append(
                f"{name}: converged={res['success']}, I RMSE="
                f"{_fmt(i_metric['rmse'])} (MAPE {_fmt(i_metric['mape'])}%), "
                f"R RMSE={_fmt(r_metric['rmse'])} (MAPE "
                f"{_fmt(r_metric['mape'])}%)")

    _section(lines, "2. Parameter estimation results")
    if estimates:
        for name, res in estimates.items():
            params = ", ".join(f"{k}={_fmt(v)}"
                               for k, v in res["parameters"].items())
            lines.append(f"{name}: {params}; R0 = {_fmt(res['R0'])}")
    else:
        lines.append("Not available.")

    _section(lines, "3. Prediction accuracy analysis")
    comparison = context.get("comparison")
    if comparison:
        for row in comparison:
            lines.append(f"{row['model']}: MSE = {_fmt(row['MSE'])}, "
                         f"MAE = {_fmt(row['MAE'])}")
        lines.append(f"Best model by MSE: {comparison[0]['model']}")
    else:
        lines.append("Not available.")

    _section(lines, "4. Sensitivity analysis results")
    ranking = context.get("sensitivity_ranking")
    if ranking:
        for name, value in ranking:
            lines.append(f"{name}: max |change in peak| = {value:.2f}%")
    else:
        lines.append("Not available.")

    _section(lines, "5. SEIR baseline")
    seir = context.get("seir")
    if seir:
        lines.append(f"R0 = {_fmt(seir['R0_basic'])}, peak infected = "
                     f"{_fmt(seir['peak_infected'])} on day "
                     f"{seir['peak_day']}, final removed = "
                     f"{_fmt(seir['final_removed'])}")
    else:
        lines.append("Not available.")

    _section(lines, "6. Latent-period infectiousness")
    latent = context.get("latent_rows")
    if latent:
        base = latent[0]["total_infected"]
        for row in latent:
            change = (row["total_infected"] - base) / base * 100.0 \
                if base else 0.0
            lines.append(f"c = {row['latent_infectiousness']:.2f}: total "
                         f"infected = {_fmt(row['total_infected'])} "
                         f"({change:+.2f}%)")
    else:
        lines.append("Not available.")

    _section(lines, "7. Isolation effect")
    isolation = context.get("isolation")
    if isolation:
        lines.append(
            f"SIR-type ODE isolation model: peak infected without isolation "
            f"= {_fmt(isolation['peak_before'])}, with isolation = "
            f"{_fmt(isolation['peak_after'])}")
    spatial = context.get("spatial")
    if spatial:
        for name in ("no_isolation", "with_isolation"):
            if name in spatial:
                item = spatial[name]
                lines.append(
                    f"Spatial {name}: mean peak infected = "
                    f"{item['mean_peak_infected']:.1f}, mean total infected = "
                    f"{item['mean_total_infected']:.1f}")
        lines.append(f"Spatial total infection reduction: "
                     f"{spatial.get('total_infection_reduction_percent', 0.0):.2f}%")
    if not isolation and not spatial:
        lines.append("Not available.")

    _section(lines, "8. Validation messages")
    messages = context.get("validation") or []
    lines.extend(messages if messages else ["No validation issues recorded."])

    lines.append("")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path
