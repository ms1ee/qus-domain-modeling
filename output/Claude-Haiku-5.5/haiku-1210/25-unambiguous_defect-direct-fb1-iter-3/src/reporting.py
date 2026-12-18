"""Text reports: SEIR run summary and the consolidated analysis summary (PRD 2.6)."""

import numpy as np


def build_seir_summary(result, model):
    """Summary text of one SEIR run (written to output/data/seir_summary.txt)."""
    infected = result["I"]
    peak = int(np.argmax(infected))
    lines = [
        "SEIR model summary",
        "=" * 40,
        f"Population N: {model.N:g}",
        f"Transmission rate beta: {model.beta:g}",
        f"Incubation-to-infection rate sigma: {model.sigma:g}",
        f"Recovery rate gamma: {model.gamma:g}",
        f"Contact rate r: {model.r:g}",
        f"Latent infectivity factor: {model.latent_infectivity:g}",
        f"Basic reproduction number R0 = beta*r/gamma: "
        f"{model.basic_reproduction_number:.4f}",
        f"Simulation length: {model.days} days (dt = {model.dt:g})",
        f"Peak infectious count: {infected[peak]:.2f} on day {peak}",
        f"Final susceptible: {result['S'][-1]:.2f}",
        f"Final exposed: {result['E'][-1]:.2f}",
        f"Final infectious: {result['I'][-1]:.2f}",
        f"Final recovered: {result['R'][-1]:.2f}",
        f"Final attack rate: {1.0 - result['S'][-1] / model.N:.4f}",
    ]
    return "\n".join(lines) + "\n"


def _fmt(value, spec=".4g"):
    """Format a number, or return 'n/a' when it is missing."""
    if value is None:
        return "n/a"
    return format(value, spec)


def build_analysis_summary(ctx):
    """Build the consolidated analysis summary from the pipeline context."""
    lines = ["ANALYSIS SUMMARY", "=" * 60, ""]

    lines.append("1. Model fit assessment")
    estimates = ctx.get("estimates") or {}
    if not ctx.get("data_loaded"):
        lines.append("   Real data were not available; data-driven fit assessment skipped.")
    for name, res in estimates.items():
        status = "converged" if res["success"] else "did not fully converge"
        rmse = ", ".join(f"RMSE({k}) = {v:,.1f}" for k, v in res["rmse"].items())
        lines.append(f"   {name}: {status}; {rmse}")
    lines.append("")

    lines.append("2. Parameter estimation results")
    for name, res in estimates.items():
        params = ", ".join(f"{p} = {v:.4g}" for p, v in res["parameters"].items())
        lines.append(f"   {name}: {params}")
        if res.get("basic_reproduction_number") is not None:
            lines.append(f"      R0 = {res['basic_reproduction_number']:.4f}")
    if not estimates:
        lines.append("   No estimates available.")
    lines.append("")

    lines.append("3. Prediction accuracy analysis")
    rows = ctx.get("comparison_rows") or []
    for row in rows:
        lines.append(f"   {row['model']} [{row['variable']}]: "
                     f"MSE = {row['MSE']:.4g}, MAE = {row['MAE']:.4g}")
    if ctx.get("best_model"):
        lines.append(f"   Best model by MSE on I: {ctx['best_model']}")
    lines.append("")

    lines.append("4. Sensitivity analysis results")
    summary = ctx.get("sensitivity_summary")
    lines.append("   " + summary.replace("\n", "\n   ") if summary
                 else "   Not available.")
    lines.append("")

    lines.append("5. Model comparison conclusions")
    lines.append(f"   SIR basic reproduction number (beta/gamma): "
                 f"{_fmt(ctx.get('sir_r0'), '.4f')}")
    lines.append(f"   SEIR basic reproduction number (beta*r/gamma): "
                 f"{_fmt(ctx.get('seir_r0'), '.4f')}")
    iso = ctx.get("isolation")
    if iso:
        lines.append(f"   Isolation: peak infectious {iso['peak_I_with']:.2f} with vs "
                     f"{iso['peak_I_without']:.2f} without isolation")
    spatial = ctx.get("spatial")
    if spatial:
        lines.append(f"   Spatial model: peak infectious {spatial['peak_I_with']:.1f} with vs "
                     f"{spatial['peak_I_without']:.1f} without isolation; final recovered "
                     f"{spatial['final_R_with']:.0f} vs {spatial['final_R_without']:.0f}")
    latent = ctx.get("latent_rows") or []
    for row in latent:
        lines.append(f"   Latent study [{row['label']}]: peak {row['peak_I']:.2f}, "
                     f"attack rate {row['final_attack_rate']:.4f}")
    lines.append("")

    lines.append("6. Data validation issues")
    issues = list(ctx.get("validation_issues") or []) + list(ctx.get("model_issues") or [])
    if issues:
        lines.extend(f"   - {issue}" for issue in issues)
    else:
        lines.append("   None.")
    return "\n".join(lines) + "\n"
