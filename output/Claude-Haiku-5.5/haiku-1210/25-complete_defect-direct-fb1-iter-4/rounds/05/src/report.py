"""Assembles the brief analysis summary report."""
from pathlib import Path

import numpy as np


def _fmt(value, digits=4):
    """Format a number for the report, handling None and NaN."""
    if value is None:
        return "n/a"
    try:
        if not np.isfinite(value):
            return "n/a"
    except TypeError:
        return str(value)
    return f"{value:.{digits}g}"


def _fit_assessment(ctx):
    fits = ctx.get("fits")
    if not fits:
        return ["No fit assessment (observed data unavailable or estimation "
                "failed)."]
    lines = []
    peak = float(np.max(ctx["series"]["I"])) if "series" in ctx else None
    for name, fit in fits.items():
        if fit is None:
            lines.append(f"{name}: fit failed")
            continue
        rmse_i = fit["rmse"].get("I")
        relative = rmse_i / peak if peak else None
        if relative is None:
            quality = "unknown"
        elif relative < 0.1:
            quality = "good"
        elif relative < 0.25:
            quality = "moderate"
        else:
            quality = "poor"
        lines.append(f"{name}: RMSE(I)={_fmt(rmse_i)}, relative to data peak="
                     f"{_fmt(relative, 3)} -> {quality} fit; "
                     f"converged={fit['success']}")
    return lines


def _parameter_lines(ctx):
    fits = ctx.get("fits")
    if not fits:
        return ["No parameter estimates available."]
    lines = []
    for name, fit in fits.items():
        if fit is None:
            lines.append(f"{name}: estimation failed")
            continue
        parts = [f"{p}={_fmt(v)}+/-{_fmt(fit['standard_errors'][p], 3)}"
                 for p, v in fit["parameters"].items()]
        lines.append(f"{name}: " + ", ".join(parts))
    return lines


def _accuracy_lines(ctx):
    rows = ctx.get("comparison")
    if not rows:
        return ["No prediction accuracy results available."]
    return [f"{r['model']} ({r['compartment']}): MSE={_fmt(r['MSE'])}, "
            f"MAE={_fmt(r['MAE'])}" for r in rows]


def _conclusion_lines(ctx):
    rows = [r for r in ctx.get("comparison") or [] if r["compartment"] == "I"]
    if not rows:
        return ["Model comparison conclusion unavailable."]
    best = min(rows, key=lambda r: r["MSE"])
    return [f"Best model for infectious cases: {best['model']} "
            f"(MSE={_fmt(best['MSE'])}).",
            "SI assumes unbounded growth without removal and therefore "
            "cannot reproduce the observed decline; compartments with "
            "removal (SIR, SEIR) are preferred."]


def _sensitivity_lines(ctx):
    sens = ctx.get("sensitivity")
    if not sens:
        return ["Sensitivity analysis unavailable."]
    lines = []
    for name, metrics in sens["elasticity"].items():
        lines.append(f"{name}: final size elasticity="
                     f"{_fmt(metrics['final_size'], 3)}, peak infected "
                     f"elasticity={_fmt(metrics['peak_infected'], 3)}")
    lines.append(f"Most influential parameter on final size: "
                 f"{sens['most_sensitive']}")
    return lines


def _isolation_lines(ctx):
    iso = ctx.get("isolation")
    if not iso:
        return ["Isolation analysis unavailable."]
    return [f"Peak infectious with isolation: {_fmt(iso['peak_I_with'])}, "
            f"without: {_fmt(iso['peak_I_without'])}",
            f"Reduction of peak infectious population: "
            f"{_fmt(iso['peak_reduction_pct'], 3)}%",
            f"Cumulative infections with isolation: "
            f"{_fmt(iso['cumulative_with'])}, without: "
            f"{_fmt(iso['cumulative_without'])}"]


def _spatial_lines(ctx):
    sp = ctx.get("spatial")
    if not sp:
        return ["Spatial simulation unavailable."]
    return [f"Peak infectious with isolation: {_fmt(sp['peak_I_with'])}, "
            f"without: {_fmt(sp['peak_I_without'])}",
            f"Total ever infected with isolation: {_fmt(sp['ever_with'])}, "
            f"without: {_fmt(sp['ever_without'])}",
            f"Animation frames written: {sp['frames']}"]


def _latent_lines(ctx):
    latent = ctx.get("latent")
    if not latent:
        return ["Latent period comparison unavailable."]
    non_inf = latent["latent_non_infectious"]["final_size"]
    inf = latent["latent_infectious"]["final_size"]
    return [f"Final size with non-infectious latent period: {_fmt(non_inf)}",
            f"Final size with infectious latent period: {_fmt(inf)}"]


def write_analysis_summary(path, ctx):
    """Write output/reports/analysis_summary.txt from the run context."""
    sections = [
        ("1. Model fit assessment", _fit_assessment(ctx)),
        ("2. Parameter estimation results", _parameter_lines(ctx)),
        ("3. Prediction accuracy analysis", _accuracy_lines(ctx)),
        ("4. Sensitivity analysis results", _sensitivity_lines(ctx)),
        ("5. Model comparison conclusions", _conclusion_lines(ctx)),
        ("6. Isolation mechanism effect", _isolation_lines(ctx)),
        ("7. Spatial Brownian simulation", _spatial_lines(ctx)),
        ("8. Latent period infectiousness", _latent_lines(ctx)),
    ]
    lines = ["Analysis summary", "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.extend("  " + item for item in body)
        lines.append("")
    if ctx.get("series_issues"):
        lines.append("Data consistency issues")
        lines.extend("  " + item for item in ctx["series_issues"])
        lines.append("")
    if ctx.get("notes"):
        lines.append("Notes")
        lines.extend("  " + item for item in ctx["notes"])
        lines.append("")
    if ctx.get("errors"):
        lines.append("Errors encountered")
        lines.extend("  " + item for item in ctx["errors"])
        lines.append("")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines), encoding="utf-8")
    return target
