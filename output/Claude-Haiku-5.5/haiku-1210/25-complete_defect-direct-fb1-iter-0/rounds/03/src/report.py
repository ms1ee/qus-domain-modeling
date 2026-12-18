"""Assembly of the brief analysis report (output/reports/analysis_summary.txt)."""

from pathlib import Path


def write_text(path, text):
    """Write text to path, creating parent folders."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return str(path)


def _section(title):
    """Heading for a report section."""
    return ["", title, "-" * len(title)]


def build_analysis_summary(context):
    """Build the analysis summary text from the results collected by main.

    Expected keys in context (all optional):
        classic, fits, comparison_rows, sensitivity_text, latent, isolation,
        spatial, validation_notes
    """
    lines = ["Analysis summary: Markov chains in infectious disease models", "=" * 62]

    lines += _section("1. Classic model results")
    for line in context.get("classic", []):
        lines.append(f"  {line}")

    lines += _section("2. Model fit assessment and parameter estimation")
    fits = context.get("fits") or {}
    if not fits:
        lines.append("  Real data was not available; no parameter estimation performed.")
    for name, res in fits.items():
        params = ", ".join(f"{k}={v:.5g}" for k, v in res["parameters"].items())
        rmse = ", ".join(f"RMSE({k})={v:.2f}" for k, v in res["rmse"].items())
        lines.append(f"  {name}: {params}; {rmse}")
        if res.get("R0") is not None:
            lines.append(f"      R0 = {res['R0']:.4f}")

    lines += _section("3. Prediction accuracy")
    rows = context.get("comparison_rows") or []
    if not rows:
        lines.append("  No prediction comparison available.")
    for row in rows:
        lines.append(f"  {row['model']}: MSE={row['MSE']:.2f}, MAE={row['MAE']:.2f}")

    lines += _section("4. Sensitivity analysis")
    sens = context.get("sensitivity_text")
    lines.append("  " + sens.replace("\n", "\n  ") if sens else "  Not available.")

    lines += _section("5. Model comparison conclusions")
    latent = context.get("latent")
    if latent:
        without = latent["without_latent_infectiousness"]["final_attack_rate"]
        with_l = latent["with_latent_infectiousness"]["final_attack_rate"]
        lines.append(f"  Final attack rate without latent infectiousness: {without:.4f}")
        lines.append(f"  Final attack rate with latent infectiousness:    {with_l:.4f}")
    isolation = context.get("isolation")
    if isolation:
        lines.append(
            f"  Isolation lowers peak infectious count from "
            f"{isolation['peak_I_before']:.2f} to {isolation['peak_I_after']:.2f} "
            f"and ever-infected from {isolation['ever_infected_before']:.1f} to "
            f"{isolation['ever_infected_after']:.1f}."
        )
    spatial = context.get("spatial")
    if spatial:
        lines.append(
            f"  Spatial model peak infections: with isolation {spatial['peak_I_with']:.1f}, "
            f"without isolation {spatial['peak_I_without']:.1f}."
        )
        lines.append(
            f"  Spatial ever-infected: with isolation {spatial['ever_with']:.1f}, "
            f"without isolation {spatial['ever_without']:.1f}."
        )

    lines += _section("6. Data validation notes")
    notes = context.get("validation_notes") or []
    if not notes:
        lines.append("  No validation issues recorded.")
    for note in notes:
        lines.append(f"  - {note}")

    return "\n".join(lines) + "\n"
