"""Text report writers for the PRD result files."""

import os

import numpy as np


def write_text(path, text):
    """Write ``text`` to ``path``, creating parent directories if needed."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def _fmt(value, digits=4):
    """Format a number, showing NaN gracefully."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not np.isfinite(number):
        return "nan"
    return f"{number:.{digits}f}"


def _estimation_block(fit):
    """Lines describing one estimation result."""
    lines = [f"Model: {fit['model']}"]
    for name, value in fit["parameters"].items():
        se = fit["standard_errors"][name]
        rel = fit["relative_errors_percent"][name]
        lines.append(f"  {name} = {value:.6f} +/- {se:.6f} "
                     f"(relative error {_fmt(rel, 2)}%)")
    lines.append(f"  R0 (beta/gamma) = {fit['R0']:.4f}")
    lines.append(f"  algorithm = {fit['algorithm']}")
    lines.append("  fit metrics:")
    for key, value in fit["metrics"].items():
        lines.append(f"    {key} = {_fmt(value, 6)}")
    return lines


def write_estimation_report(path, sir_fit, seir_fit, n_days):
    """Write output/results/parameter_estimation.txt."""
    lines = ["Parameter estimation results (Hubei Province COVID-19 data)",
             f"Observation window: {n_days} daily intervals", ""]
    lines += _estimation_block(sir_fit) if sir_fit else ["SIR fit not available"]
    lines.append("")
    lines += _estimation_block(seir_fit) if seir_fit else ["SEIR fit not available"]
    lines.append("")
    lines.append("Standard errors are asymptotic approximations from the "
                 "Jacobian of the weighted residuals.")
    return write_text(path, "\n".join(lines) + "\n")


def write_model_comparison(path, comparison_df):
    """Write results/model_comparison.txt with MSE/MAE per model and variable."""
    lines = ["Model prediction error comparison (fitted parameters)", ""]
    lines.append(comparison_df.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
    lines.append("")
    if comparison_df.empty:
        lines.append("No comparison results available.")
    else:
        best = comparison_df.loc[comparison_df.groupby("variable")["MSE"].idxmin()]
        for _, row in best.iterrows():
            lines.append(f"Lowest MSE for {row['variable']}: {row['model']} "
                         f"(MSE={row['MSE']:.4f}, MAE={row['MAE']:.4f})")
    return write_text(path, "\n".join(lines) + "\n")


def write_sensitivity_summary(path, sensitivity_lines):
    """Write results/sensitivity_analysis_summary.txt."""
    lines = ["Parameter sensitivity analysis summary", ""] + list(sensitivity_lines)
    return write_text(path, "\n".join(lines) + "\n")


def write_latent_comparison(path, latent_df):
    """Write results/latent_period_comparison.txt."""
    lines = ["Infectiousness during the incubation (latent) period",
             "latent_infectivity = 0 means exposed individuals are not infectious.",
             "", latent_df.to_string(index=False, float_format=lambda v: f"{v:.4f}")]
    if not latent_df.empty:
        base = latent_df.iloc[0]
        for _, row in latent_df.iloc[1:].iterrows():
            delta = row["peak_infected"] - base["peak_infected"]
            lines.append(f"latent_infectivity={row['latent_infectivity']:.2f}: "
                         f"peak infected change = {delta:+.2f} "
                         f"compared with the non-infectious baseline")
    return write_text(path, "\n".join(lines) + "\n")


def build_analysis_summary(ctx):
    """Assemble the analysis summary text (output/reports/analysis_summary.txt).

    ``ctx`` may contain: "sir_result", "seir_result", "sir_R0", "fits"
    (dict with "sir"/"seir"), "comparison" (DataFrame), "sensitivity_lines"
    (list of str), "latent" (DataFrame), "isolation" (dict), "spatial"
    (DataFrame), "issues" (list of str), "failures" (list of str).
    Missing entries are reported as unavailable.
    """
    lines = ["ANALYSIS SUMMARY",
             "Markov chain / SIR-SEIR epidemic models with Brownian motion", ""]

    lines.append("1. Model fit assessment")
    fits = ctx.get("fits") or {}
    if fits.get("sir") or fits.get("seir"):
        for key in ("sir", "seir"):
            fit = fits.get(key)
            if fit is None:
                lines.append(f"  {key.upper()}: fit not available")
                continue
            r2_i = fit["metrics"].get("I_R2", float("nan"))
            verdict = ("good" if np.isfinite(r2_i) and r2_i >= 0.8
                       else "moderate" if np.isfinite(r2_i) and r2_i >= 0.5
                       else "poor")
            lines.append(f"  {fit['model']}: infectious-curve R^2 = {_fmt(r2_i)} "
                         f"-> {verdict} fit")
    else:
        lines.append("  real-data fit not available")
    if ctx.get("sir_result") is not None:
        lines.append(f"  Classic SIR basic reproduction number R0 = "
                     f"{_fmt(ctx.get('sir_R0'), 4)}")
    lines.append("")

    lines.append("2. Parameter estimation results")
    for key in ("sir", "seir"):
        fit = fits.get(key)
        if fit is None:
            lines.append(f"  {key.upper()}: not available")
            continue
        params = ", ".join(f"{k}={v:.5f}" for k, v in fit["parameters"].items())
        lines.append(f"  {fit['model']}: {params}; R0={fit['R0']:.4f}")
    lines.append("")

    lines.append("3. Prediction accuracy analysis")
    comparison = ctx.get("comparison")
    if comparison is not None and not comparison.empty:
        for _, row in comparison.iterrows():
            lines.append(f"  {row['model']} {row['variable']}: MSE={row['MSE']:.4f}, "
                         f"MAE={row['MAE']:.4f}")
    else:
        lines.append("  prediction comparison not available")
    lines.append("")

    lines.append("4. Sensitivity analysis results")
    sens = ctx.get("sensitivity_lines") or []
    lines += [f"  {line}" for line in sens] if sens else ["  not available"]
    lines.append("")

    lines.append("5. Model comparison conclusions")
    if comparison is not None and not comparison.empty:
        best = comparison.loc[comparison.groupby("variable")["MSE"].idxmin()]
        for _, row in best.iterrows():
            lines.append(f"  Most accurate for {row['variable']}: {row['model']}")
    if ctx.get("seir_result") is not None:
        seir = ctx["seir_result"]
        lines.append(f"  Classic SEIR peak infected = {np.max(seir['I']):.1f} "
                     f"at day {int(np.argmax(seir['I']))}")
    lines.append("")

    lines.append("6. Isolation, latent period and spatial findings")
    iso = ctx.get("isolation")
    if iso:
        lines.append(f"  Isolation SEIR: peak infected without isolation = "
                     f"{iso['baseline_peak']:.1f}, with isolation = "
                     f"{iso['isolated_peak']:.1f}")
        lines.append(f"  Cumulative infections without isolation = "
                     f"{iso['baseline_total']:.1f}, with isolation = "
                     f"{iso['isolated_total']:.1f}")
    else:
        lines.append("  isolation comparison not available")
    latent = ctx.get("latent")
    if latent is not None and not latent.empty:
        lines.append("  Latent-period infectiousness increases peak infected: "
                     + ("yes" if latent["peak_infected"].iloc[-1]
                        > latent["peak_infected"].iloc[0] else "no"))
    spatial = ctx.get("spatial")
    if spatial is not None and not spatial.empty:
        for _, row in spatial.iterrows():
            lines.append(f"  Spatial model, {row['scenario']}: mean peak infected = "
                         f"{row['mean_peak_infected']:.1f}, mean total infected = "
                         f"{row['mean_total_infected']:.1f}")
    else:
        lines.append("  spatial comparison not available")
    lines.append("")

    issues = ctx.get("issues") or []
    failures = ctx.get("failures") or []
    lines.append("7. Data validation and run status")
    lines += [f"  data issue: {item}" for item in issues] or ["  no data issues recorded"]
    lines += [f"  step failed: {item}" for item in failures] or ["  all steps completed"]
    return "\n".join(lines) + "\n"
