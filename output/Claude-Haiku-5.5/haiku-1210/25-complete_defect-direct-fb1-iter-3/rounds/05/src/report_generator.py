"""Builds the brief analysis summary report."""

import os


def _format_fit(fit):
    """Text lines describing one parameter estimation result."""
    if fit is None:
        return ["  Estimation not available."]
    lines = [f"  Model: {fit['model']}, converged: {fit['converged']}"]
    for name, value in fit["parameters"].items():
        lines.append(f"  {name} = {value:.6f} (SE {fit['standard_errors'][name]:.6f})")
    lines.append(f"  R0 = {fit['R0']:.4f}")
    lines.append(f"  RMSE I = {fit['rmse_I']:.2f}, RMSE R = {fit['rmse_R']:.2f}")
    return lines


def write_analysis_summary(path, data_issues=None, sir_fit=None, seir_fit=None,
                           comparison=None, sensitivity_indices=None,
                           latent_table=None, isolation_summary=None,
                           spatial_summary=None, seir_summary=None):
    """Write the analysis summary report to ``path``."""
    lines = ["Analysis summary", "=" * 60, ""]

    lines.append("1. Model fit assessment")
    if seir_summary:
        lines.append(f"  SEIR (PRD parameters): R0 = {seir_summary['R0']:.4f}, "
                     f"peak infected = {seir_summary['peak_I']:.2f} on day {seir_summary['peak_day']}, "
                     f"final size = {seir_summary['final_size']:.2f}")
    if sir_fit is not None and seir_fit is not None:
        better = "SIR" if sir_fit["rmse_I"] <= seir_fit["rmse_I"] else "SEIR"
        lines.append(f"  On Hubei data, {better} gives the lower infected-series RMSE "
                     f"(SIR {sir_fit['rmse_I']:.2f}, SEIR {seir_fit['rmse_I']:.2f}).")
    lines.append("")

    lines.append("2. Data integrity")
    if data_issues is None:
        lines.append("  Real data not available; real-data stages were skipped.")
    elif not data_issues:
        lines.append("  No integrity problems detected.")
    else:
        lines += [f"  - {issue}" for issue in data_issues]
    lines.append("")

    lines.append("3. Parameter estimation results")
    lines.append("  SIR:")
    lines += _format_fit(sir_fit)
    lines.append("  SEIR:")
    lines += _format_fit(seir_fit)
    lines.append("")

    lines.append("4. Prediction accuracy analysis")
    if comparison is not None:
        lines.append(comparison.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    else:
        lines.append("  Not available.")
    lines.append("")

    lines.append("5. Sensitivity analysis results")
    if sensitivity_indices:
        for item in sensitivity_indices:
            lines.append(f"  {item['model']} {item['parameter']}: "
                         f"S(peak_I) = {item['index_peak_I']:.4f}, "
                         f"S(final_size) = {item['index_final_size']:.4f}")
    else:
        lines.append("  Not available.")
    lines.append("")

    lines.append("6. Model comparison conclusions")
    if latent_table is not None:
        lines.append("  Incubation-period infectiousness (SEIR):")
        lines.append(latent_table.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    if isolation_summary:
        lines.append(f"  Isolation: peak infected reduced from {isolation_summary['peak_without']:.1f} "
                     f"to {isolation_summary['peak_with']:.1f} "
                     f"({isolation_summary['peak_reduction_pct']:.1f}%); "
                     f"cumulative infections reduced by {isolation_summary['cumulative_reduction_pct']:.1f}%.")
    if spatial_summary:
        lines.append(f"  Spatial model: peak infected {spatial_summary['peak_with']:.1f} with isolation "
                     f"vs {spatial_summary['peak_without']:.1f} without "
                     f"(reduction {spatial_summary['peak_reduction_pct']:.1f}%).")
    lines.append("")

    try:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except OSError as exc:
        raise OSError(f"cannot write {path}: {exc}") from exc
    return path
