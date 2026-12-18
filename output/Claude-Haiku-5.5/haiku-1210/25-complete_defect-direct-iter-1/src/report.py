"""Analysis summary report (output/reports/analysis_summary.txt)."""

import io_utils


def _fmt_fit(fit):
    """Format the parameter block of one fit dictionary."""
    if not fit:
        return ["  not available (real data missing or fit failed)"]
    lines = []
    for name, info in fit["parameters"].items():
        lines.append(f"  {name} = {info['value']:.6g} (standard error {info['se']:.6g})")
    lines.append(f"  R0 = {fit['R0']:.6g}")
    return lines


def build_summary(results):
    """Build the analysis summary text from the results dictionary of the run."""
    lines = ["ANALYSIS SUMMARY", "Markov chains in infectious disease models with Brownian motion",
             "=" * 70, ""]

    lines.append("1. Model fit assessment")
    lines.append(f"   SIR basic reproduction number (beta/gamma, PRD simulation): "
                 f"{results.get('R0_SIR', float('nan')):.6g}")
    lines.append(f"   SEIR basic reproduction number (PRD simulation): "
                 f"{results.get('R0_SEIR', float('nan')):.6g}")
    sir_fit, seir_fit = results.get("sir_fit"), results.get("seir_fit")
    if sir_fit:
        lines.append(f"   SIR fit RMSE: I={sir_fit['rmse_I']:.6g}, R={sir_fit['rmse_R']:.6g}")
    if seir_fit:
        lines.append(f"   SEIR fit RMSE: I={seir_fit['rmse_I']:.6g}, R={seir_fit['rmse_R']:.6g}")
    lines.append("")

    lines.append("2. Parameter estimation results")
    lines.append("   SIR:")
    lines.extend(_fmt_fit(sir_fit))
    lines.append("   SEIR:")
    lines.extend(_fmt_fit(seir_fit))
    lines.append("")

    lines.append("3. Prediction accuracy analysis")
    table = results.get("comparison")
    if table is not None:
        for _, row in table.iterrows():
            lines.append(f"   {row['model']} {row['variable']}: MSE={row['MSE']:.6g}, "
                         f"MAE={row['MAE']:.6g}")
    else:
        lines.append("   not available")
    lines.append("")

    lines.append("4. Sensitivity analysis results")
    sens = results.get("sensitivity_summary")
    lines.extend([f"   {s}" for s in sens] if sens else ["   not available"])
    lines.append("")

    lines.append("5. Model comparison conclusions")
    if table is not None and len(table):
        ranking = table.groupby("model")["MSE"].mean().sort_values()
        lines.append(f"   Best model by average MSE: {ranking.index[0]}")
    lines.append("   Prediction errors are computed on the Hubei daily series; "
                 "smaller MSE/MAE means better agreement with the data.")
    lines.append("")

    lines.append("6. Improved isolation model")
    iso = results.get("isolation")
    if iso:
        lines.append(f"   Peak infectious without isolation: {iso['peak_without']:.6g}")
        lines.append(f"   Peak infectious with isolation:    {iso['peak_with']:.6g}")
        lines.append(f"   Reduction of peak: {iso['reduction_percent']:.2f}%")
        lines.append(f"   Cumulative infections without/with isolation: "
                     f"{iso['cumulative_without']:.6g} / {iso['cumulative_with']:.6g}")
    else:
        lines.append("   not available")
    lines.append("")

    lines.append("7. Spatial Brownian motion model")
    spatial = results.get("spatial")
    if spatial:
        lines.append(f"   Peak infectious without isolation: {spatial['peak_without']:.6g}")
        lines.append(f"   Peak infectious with isolation:    {spatial['peak_with']:.6g}")
        lines.append(f"   Final recovered without/with isolation: "
                     f"{spatial['final_recovered_without']:.6g} / "
                     f"{spatial['final_recovered_with']:.6g}")
    else:
        lines.append("   not available")
    lines.append("")

    lines.append("8. Latent period infectiousness")
    latent = results.get("latent_summary")
    lines.append(f"   {latent}" if latent else "   not available")
    lines.append("")

    errors = results.get("errors")
    if errors:
        lines.append("Steps that failed during this run (see log): " + ", ".join(errors))
    return "\n".join(lines) + "\n"


def write_summary(results, path):
    """Build and write the analysis summary; returns the written path."""
    return io_utils.write_text(path, build_summary(results))
