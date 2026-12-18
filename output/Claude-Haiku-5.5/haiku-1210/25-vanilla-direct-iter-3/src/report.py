"""Writers for text/CSV result files and the consolidated analysis report."""

from pathlib import Path

import numpy as np


def write_lines(path, lines):
    """Write text lines (UTF-8) to ``path``, creating parent folders."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(path)


def write_csv(df, path):
    """Write a pandas DataFrame to CSV, creating parent folders."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, float_format="%.6g")
    return str(path)


def write_seir_summary(result, population, path):
    """Summary of the SEIR simulation with a result consistency check."""
    total = result["S"] + result["E"] + result["I"] + result["R"]
    max_dev = float(np.max(np.abs(total - population)))
    peak_idx = int(np.argmax(result["I"]))
    lines = [
        "SEIR model summary",
        "=" * 40,
        f"Population N: {population:g}",
        f"Basic reproduction number R0: {result['R0_basic']:.4f}",
        f"Peak infectious: {result['I'][peak_idx]:.2f} at day {result['time'][peak_idx]:.0f}",
        f"Final susceptible: {result['S'][-1]:.2f}",
        f"Final recovered: {result['R'][-1]:.2f}",
        f"Consistency check (max |S+E+I+R-N|): {max_dev:.6g} -> "
        f"{'OK' if max_dev <= 1e-6 * max(1.0, population) else 'FAILED'}",
    ]
    return write_lines(path, lines)


def write_parameter_estimation(estimates, path):
    """Write fitted parameter values, standard errors and fit errors."""
    lines = ["Parameter estimation results (observed Hubei COVID-19 data)", "=" * 60]
    for name in ("SI", "SIR", "SEIR"):
        est = estimates.get(name, {})
        lines.append("")
        lines.append(f"Model: {name}")
        if "error" in est:
            lines.append(f"  status: FAILED ({est['error']})")
            continue
        for param, value in est["values"].items():
            se = est["std_errors"][param]
            lines.append(f"  {param} = {value:.6f} +/- {se:.6f} (std. error)")
        if "R0_basic" in est:
            lines.append(f"  R0 (basic reproduction number) = {est['R0_basic']:.4f}")
        for key in ("rmse_I", "mae_I", "rmse_R", "mae_R"):
            if key in est:
                lines.append(f"  {key} = {est[key]:.4f}")
        lines.append(f"  converged = {est['success']}, cost = {est['cost']:.6g}, "
                     f"observations = {est['n_obs']}")
    return write_lines(path, lines)


def write_model_comparison(comparison, path):
    """Write MSE/MAE/RMSE of each model against observed active cases."""
    lines = ["Model prediction error comparison (active infectious cases)", "=" * 60]
    lines.append(f"{'model':<8}{'MSE':>18}{'MAE':>18}{'RMSE':>18}  status")
    for row in comparison["rows"]:
        lines.append(
            f"{row['model']:<8}{row['MSE']:>18.4f}{row['MAE']:>18.4f}{row['RMSE']:>18.4f}  {row['status']}"
        )
    lines.append("")
    best = comparison.get("best")
    lines.append(f"Best model (lowest MSE): {best if best else 'none'}")
    return write_lines(path, lines)


def write_sensitivity_summary(elasticities, path):
    """Write the elasticity of peak infection, R0 and final size per parameter."""
    lines = ["Sensitivity analysis summary (SEIR, central difference +/-10%)", "=" * 60]
    for param, values in elasticities.items():
        lines.append(
            f"{param:<8} peak elasticity={values['peak_infectious']:+.4f}  "
            f"R0 elasticity={values['R0_basic']:+.4f}  "
            f"final size elasticity={values['final_size']:+.4f}"
        )
    ranked = sorted(elasticities.items(), key=lambda kv: abs(kv[1]["peak_infectious"]), reverse=True)
    if ranked:
        lines.append("")
        lines.append("Most influential parameter on peak infections: " + ranked[0][0])
    return write_lines(path, lines)


def write_latent_comparison(rows, path):
    """Write the comparison of models with and without latent-period infectiousness."""
    lines = ["Latent-period infectiousness comparison (SEIR)", "=" * 60]
    for row in rows:
        lines.append(f"Scenario: {row['scenario']}")
        lines.append(f"  latent infectivity factor = {row['latent_infectivity']:.2f}")
        lines.append(f"  R0 (basic)                = {row['R0_basic']:.4f}")
        lines.append(f"  peak infectious           = {row['peak_infectious']:.2f} at day {row['peak_day']:.0f}")
        lines.append(f"  peak exposed              = {row['peak_exposed']:.2f}")
        lines.append(f"  final size (ever infected)= {row['final_size']:.2f}")
        lines.append("")
    return write_lines(path, lines)


def write_analysis_summary(sections, path):
    """Write the consolidated analysis report.

    ``sections`` is a list of ``(heading, [lines])`` tuples.
    """
    lines = ["Analysis summary", "=" * 60]
    for heading, body in sections:
        lines.append("")
        lines.append(heading)
        lines.append("-" * len(heading))
        lines.extend(body)
    return write_lines(path, lines)
