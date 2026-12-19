"""Text reports: SEIR summary and the overall analysis summary."""

import math

from utils import write_text


def _fmt(value, spec="{:.4f}"):
    """Format numbers safely; missing or non-finite values print as n/a."""
    if value is None:
        return "n/a"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(number):
        return "n/a"
    return spec.format(number)


def write_seir_summary(path, result, metrics):
    """Write a short summary of the SEIR run to ``path``."""
    lines = [
        "SEIR model summary",
        "=" * 40,
        f"Basic reproduction number R0 = {_fmt(metrics.get('R0_basic'))}",
        f"Peak infectious count = {_fmt(metrics.get('peak_infected'), '{:.1f}')}",
        f"Peak day = {_fmt(metrics.get('peak_day'), '{:.0f}')}",
        f"Total infected by end = {_fmt(metrics.get('total_infected'), '{:.1f}')}",
        f"Final recovered = {_fmt(metrics.get('final_recovered'), '{:.1f}')}",
        f"Simulated days = {len(result['time']) - 1}",
    ]
    return write_text(path, "\n".join(lines) + "\n")


def write_analysis_summary(path, context, status):
    """Write the overall analysis report (output/reports/analysis_summary.txt)."""
    lines = ["Analysis summary", "=" * 40, ""]

    lines.append("1. Model fit assessment")
    fits = context.get("fits") or {}
    if not fits:
        lines.append("  Real-data fitting was not performed.")
    for name, fit in fits.items():
        if fit:
            lines.append(f"  {name}: R^2 = {_fmt(fit['r2'])}, RMSE = {_fmt(fit['rmse'], '{:.2f}')}")
        else:
            lines.append(f"  {name}: fit unavailable")
    lines.append("")

    lines.append("2. Parameter estimation results")
    for name, fit in fits.items():
        if not fit:
            continue
        parts = [f"{k} = {_fmt(v, '{:.6g}')}" for k, v in fit["values"].items()]
        lines.append(f"  {name}: " + ", ".join(parts))
    lines.append("")

    lines.append("3. Prediction accuracy analysis")
    comparison = context.get("comparison") or {}
    metrics = comparison.get("metrics", {})
    if not metrics:
        lines.append("  No prediction metrics available.")
    for name, m in metrics.items():
        lines.append(f"  {name}: MSE = {_fmt(m['MSE'], '{:.4e}')}, MAE = {_fmt(m['MAE'], '{:.4e}')}")
    lines.append("")

    lines.append("4. Sensitivity analysis results")
    sensitivity = context.get("sensitivity") or {}
    elasticities = sensitivity.get("elasticities", {})
    if not elasticities:
        lines.append("  Sensitivity analysis not available.")
    for name, value in elasticities.items():
        lines.append(f"  elasticity of peak infected w.r.t. {name} = {_fmt(value)}")
    lines.append("")

    lines.append("5. Model comparison conclusions")
    lines.append(f"  Best predictive model on observed data: {comparison.get('best') or 'n/a'}")
    latent = context.get("latent")
    if latent:
        a = latent["exposed_not_infectious"]["total_infected"]
        b = latent["exposed_infectious"]["total_infected"]
        lines.append(
            f"  Infectious incubation period raises total infections from {_fmt(a, '{:.0f}')} "
            f"to {_fmt(b, '{:.0f}')}"
        )
    seir = context.get("seir")
    if seir:
        lines.append(f"  SEIR basic reproduction number R0 = {_fmt(seir.get('R0_basic'))}")
    sir = context.get("sir")
    if sir:
        lines.append(f"  SIR basic reproduction number R0 = {_fmt(sir.get('R0'))}")
    lines.append("")

    lines.append("6. Isolation measures")
    isolation = context.get("isolation")
    if isolation:
        lines.append(
            f"  Peak infectious count: without isolation {_fmt(isolation['peak_I_baseline'], '{:.0f}')}, "
            f"with isolation {_fmt(isolation['peak_I_isolated'], '{:.0f}')}"
        )
        lines.append(
            f"  Total infections: without isolation {_fmt(isolation['total_baseline'], '{:.0f}')}, "
            f"with isolation {_fmt(isolation['total_isolated'], '{:.0f}')}"
        )
    else:
        lines.append("  Isolation model not available.")
    spatial = context.get("spatial")
    if spatial and spatial.get("effect"):
        effect = spatial["effect"]
        lines.append(
            f"  Spatial model: mean total infections with isolation "
            f"{_fmt(effect['isolation']['mean_total_infected'], '{:.1f}')} vs without "
            f"{_fmt(effect['no_isolation']['mean_total_infected'], '{:.1f}')}; "
            f"reduction {_fmt(effect['reduction_percent'], '{:.1f}')}%"
        )
    else:
        lines.append("  Spatial isolation analysis not available.")
    lines.append("")

    lines.append("7. Pipeline status")
    for name, state in status.items():
        lines.append(f"  {name}: {state}")
    lines.append("")
    return write_text(path, "\n".join(lines))
