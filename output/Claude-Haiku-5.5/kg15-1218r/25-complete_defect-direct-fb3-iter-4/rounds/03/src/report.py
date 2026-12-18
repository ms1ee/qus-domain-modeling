"""Writers for the text and CSV result files and the analysis summary report."""

import math
from pathlib import Path

import numpy as np


def write_text(path, lines):
    """Write lines of text to a UTF-8 file, creating parent directories."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return str(out)


def _fmt(value, digits=6):
    """Format a number compactly; None and NaN become readable placeholders."""
    if value is None:
        return "n/a"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(number):
        return "nan"
    return f"{number:.{digits}g}"


def write_seir_summary(path, result):
    """Summary of a standard SEIR simulation."""
    infected = np.asarray(result["I"], dtype=float)
    peak_day = int(np.argmax(infected))
    lines = [
        "SEIR model simulation summary",
        "=============================",
        f"Simulated days: {len(infected) - 1}",
        f"Basic reproduction number R0 = beta/gamma: {_fmt(result['R0_basic'])}",
        f"Peak infectious count: {_fmt(infected[peak_day], 8)} at day {peak_day}",
        f"Final susceptible: {_fmt(result['S'][-1], 8)}",
        f"Final exposed: {_fmt(result['E'][-1], 8)}",
        f"Final infectious: {_fmt(result['I'][-1], 8)}",
        f"Final recovered: {_fmt(result['R'][-1], 8)}",
    ]
    return write_text(path, lines)


def write_parameter_estimation(path, estimates):
    """Write fitted parameter values, standard errors and fit statistics."""
    lines = [
        "Parameter estimation results (Hubei Province COVID-19 data)",
        "=" * 60,
        "Standard errors are asymptotic (from the least-squares Jacobian).",
        "",
    ]
    for name, est in estimates.items():
        lines.append(f"Model: {name}")
        for param, value in est["parameters"].items():
            se = est["std_errors"].get(param, float("nan"))
            lines.append(f"  {param} = {_fmt(value)} +/- {_fmt(se)}")
        lines.append(f"  R0 (beta/gamma) = {_fmt(est['R0'])}")
        lines.append(f"  RMSE of cumulative infections = {_fmt(est['rmse_cumulative'])}")
        lines.append(f"  Optimiser = {est['method']}, converged = {est['success']}")
        lines.append(f"  Message = {est['message']}")
        lines.append("")
    return write_text(path, lines)


def write_model_comparison(path, rows):
    """Write MSE and MAE for each model and prediction target."""
    lines = [
        "Model prediction accuracy comparison (Hubei Province COVID-19 data)",
        "=" * 66,
        f"{'model':<8}{'target':<32}{'MSE':>16}{'MAE':>16}",
    ]
    for row in rows:
        lines.append(f"{row['model']:<8}{row['target']:<32}"
                     f"{_fmt(row['MSE'], 8):>16}{_fmt(row['MAE'], 8):>16}")
    cumulative = [r for r in rows if r["target"].startswith("cumulative")]
    if cumulative:
        best = min(cumulative, key=lambda r: r["MSE"])
        lines.append("")
        lines.append(f"Best model on cumulative infections (lowest MSE): {best['model']}")
    return write_text(path, lines)


def write_sensitivity_summary(path, lines):
    """Write the sensitivity summary lines."""
    return write_text(path, lines)


def write_latent_period_comparison(path, rows):
    """Write the comparison of SEIR runs with and without latent infectiousness."""
    lines = ["Latent-period infectiousness comparison (SEIR)", "=" * 50]
    for row in rows:
        lines.append(f"Scenario: {row['scenario']}")
        lines.append(f"  latent infectivity = {_fmt(row['latent_infectivity'])}")
        lines.append(f"  R0 (basic) = {_fmt(row['R0_basic'])}")
        lines.append(f"  peak exposed = {_fmt(row['peak_E'], 8)}")
        lines.append(f"  peak infectious = {_fmt(row['peak_I'], 8)} at day {row['peak_day']}")
        lines.append(f"  final recovered fraction = {_fmt(row['final_R_fraction'])}")
        lines.append(f"  total infected fraction = {_fmt(row['total_infected_fraction'])}")
        lines.append("")
    return write_text(path, lines)


def build_analysis_sections(data_info=None, estimates=None, comparison_rows=None,
                            sensitivity_lines=None, latent_rows=None,
                            isolation_info=None, spatial_info=None, classic_info=None):
    """Assemble the sections of the analysis summary; any argument may be None."""
    sections = []

    lines = []
    if data_info:
        lines.append(f"Raw records loaded: {data_info['rows']}")
        lines.append(f"Population used: {data_info['population']:.0f}")
        lines.append(f"Automatic corrections applied to raw series: {data_info['corrections']}")
        issues = data_info["issues"]
        lines.append("Input integrity issues: " + ("none" if not issues else "; ".join(issues)))
    else:
        lines.append("Real data not available; data-driven sections were skipped.")
    sections.append(("1. Data summary", lines))

    lines = []
    if estimates:
        for name, est in estimates.items():
            lines.append(f"{name}: converged={est['success']}, RMSE(cumulative)="
                         f"{_fmt(est['rmse_cumulative'])}, optimiser={est['method']}")
    if comparison_rows:
        cumulative = [r for r in comparison_rows if r["target"].startswith("cumulative")]
        if cumulative:
            best = min(cumulative, key=lambda r: r["MSE"])
            lines.append(f"Best model on cumulative infections: {best['model']} "
                         f"(MSE={_fmt(best['MSE'], 4)})")
    if not lines:
        lines.append("No fit assessment available.")
    sections.append(("2. Model fit assessment", lines))

    lines = []
    if estimates:
        for name, est in estimates.items():
            params = ", ".join(f"{p}={_fmt(v)} (+/-{_fmt(est['std_errors'][p])})"
                               for p, v in est["parameters"].items())
            lines.append(f"{name}: {params}; R0={_fmt(est['R0'])}")
    else:
        lines.append("Parameter estimation not available.")
    sections.append(("3. Parameter estimation results", lines))

    lines = []
    if comparison_rows:
        for row in comparison_rows:
            lines.append(f"{row['model']} [{row['target']}]: MSE={_fmt(row['MSE'], 6)}, "
                         f"MAE={_fmt(row['MAE'], 6)}")
    else:
        lines.append("Prediction errors not available.")
    sections.append(("4. Prediction accuracy analysis", lines))

    lines = list(sensitivity_lines) if sensitivity_lines else ["Sensitivity analysis not available."]
    sections.append(("5. Sensitivity analysis results", lines))

    lines = []
    if classic_info:
        for key, value in classic_info.items():
            lines.append(f"{key}: {_fmt(value)}")
    if latent_rows:
        base, latent = latent_rows[0], latent_rows[1]
        lines.append(f"Latent infectiousness: peak infectious {_fmt(base['peak_I'], 6)} "
                     f"-> {_fmt(latent['peak_I'], 6)}; total infected fraction "
                     f"{_fmt(base['total_infected_fraction'])} -> "
                     f"{_fmt(latent['total_infected_fraction'])}")
    if isolation_info:
        lines.append(f"Isolation: peak infectious {_fmt(isolation_info['peak_I_baseline'], 6)} "
                     f"without vs {_fmt(isolation_info['peak_I_isolation'], 6)} with isolation; "
                     f"total infected {_fmt(isolation_info['infected_baseline'], 6)} without vs "
                     f"{_fmt(isolation_info['infected_isolation'], 6)} with isolation")
    if spatial_info:
        lines.append(f"Spatial model: peak infectious {_fmt(spatial_info['peak_I_control'], 6)} "
                     f"without vs {_fmt(spatial_info['peak_I_isolation'], 6)} with isolation; "
                     f"ever infected {_fmt(spatial_info['infected_control'], 6)} without vs "
                     f"{_fmt(spatial_info['infected_isolation'], 6)} with isolation")
    if not lines:
        lines.append("No conclusions available.")
    sections.append(("6. Model comparison conclusions", lines))
    return sections


def write_analysis_summary(path, sections):
    """Write the analysis summary report from (title, lines) sections."""
    lines = ["Analysis summary: Markov chain and Brownian motion models of infectious disease",
             "=" * 80, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    return write_text(path, lines)
