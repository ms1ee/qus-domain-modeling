"""Text report helpers: generic line writer and the analysis summary (PRD 2.6)."""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


def write_lines(path, lines) -> bool:
    """Write a list of lines to a UTF-8 text file. Returns False on failure."""
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(str(line) for line in lines) + "\n")
        return True
    except OSError as exc:
        logger.error("could not write %s: %s", path, exc)
        return False


def build_summary(ctx: dict) -> list:
    """Build the analysis summary lines from the collected results.

    Expected keys (all optional): sir_r0, seir_r0, estimates, metrics,
    sensitivity_lines, latent, isolation, spatial, notes, mapping_accuracy.
    """
    lines = [
        "Analysis summary",
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
        "1. Model fit assessment",
    ]
    estimates = ctx.get("estimates") or {}
    if estimates:
        for name, result in estimates.items():
            rmse = result.get("rmse", {})
            if rmse:
                lines.append(f"   {name}: RMSE(I)={rmse['I']:.2f}, RMSE(R)={rmse['R']:.2f}, "
                             f"converged={result['success']}")
            else:
                lines.append(f"   {name}: fit could not be evaluated")
    else:
        lines.append("   real-data fit not available")
    if ctx.get("mapping_accuracy") is not None:
        lines.append(f"   column mapping accuracy: {ctx['mapping_accuracy']:.0%}")
    lines.append("")

    lines.append("2. Parameter estimation results")
    for name, result in estimates.items():
        values = ", ".join(f"{p.parameter_name}={p.estimated_value:.4g}"
                           f" (+/-{p.estimation_error:.2g})" for p in result["parameters"])
        lines.append(f"   {name}: {values}")
    if not estimates:
        lines.append("   not available")
    lines.append("")

    lines.append("3. Prediction accuracy analysis")
    metrics = ctx.get("metrics") or []
    for metric in metrics:
        lines.append(f"   {metric.model} {metric.variable}: MSE={metric.mse:.4f}, "
                     f"MAE={metric.mae:.4f}")
    if not metrics:
        lines.append("   not available")
    lines.append("")

    lines.append("4. Sensitivity analysis")
    for line in ctx.get("sensitivity_lines") or ["   not available"]:
        lines.append(f"   {line}" if line else "")
    lines.append("")

    lines.append("5. Model comparison conclusions")
    if ctx.get("sir_r0") is not None:
        lines.append(f"   SIR basic reproduction number R0 = beta/gamma = {ctx['sir_r0']:.4f}")
    if ctx.get("seir_r0") is not None:
        lines.append(f"   SEIR basic reproduction number R0 = beta*r/gamma = {ctx['seir_r0']:.4f}")
    latent = ctx.get("latent") or {}
    if latent:
        lines.append("   Infectious latent period increases the epidemic peak when the peak "
                     "infected of k>0 exceeds that of k=0:")
        for label, stats in latent.items():
            lines.append(f"     {label}: peak infected={stats['peak_infected']:.1f}, "
                         f"final size={stats['final_size']:.1f}")
    isolation = ctx.get("isolation")
    if isolation:
        b = isolation["baseline_stats"]
        i = isolation["isolation_stats"]
        lines.append(f"   Isolation measures (ODE model): peak infected {b['peak_infected']:.1f} "
                     f"-> {i['peak_infected']:.1f}")
    spatial = ctx.get("spatial") or {}
    if spatial:
        lines.append("   Spatial isolation strategies (final size of the epidemic):")
        for name, stats in spatial.items():
            lines.append(f"     {name}: final size={stats['final_size']:.1f}, "
                         f"peak infected={stats['peak_infected']:.1f}")
    lines.append("")

    notes = ctx.get("notes") or []
    if notes:
        lines.append("Notes and issues encountered")
        lines.extend(f"   - {note}" for note in notes)
        lines.append("")
    return lines


def write_analysis_summary(path, ctx: dict) -> bool:
    """Write output/reports/analysis_summary.txt."""
    return write_lines(path, build_summary(ctx))
