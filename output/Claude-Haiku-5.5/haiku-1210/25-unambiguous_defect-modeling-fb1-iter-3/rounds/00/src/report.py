"""Assembly of the analysis summary report (output/reports/analysis_summary.txt)."""

from dataclasses import dataclass

from utils import get_logger, write_lines

logger = get_logger(__name__)


@dataclass
class AnalysisReport:
    """Path of the written report and its main conclusions."""

    file_path: str
    conclusions: str


def build_analysis_report(context, output_path):
    """Write the analysis summary from the results collected in ``context``.

    Recognised context keys (all optional): data_summary, fits, comparison,
    sensitivity_ranking, latent, isolation, spatial, classic.
    """
    conclusions = []
    lines = [
        "Analysis summary: Markov-chain / SEIR infectious disease models with Brownian motion",
        "=" * 84,
        "",
        "1. Data preparation",
    ]
    for item in context.get("data_summary", ["Real data not available: raw data could not be loaded."]):
        lines.append(f"   {item}")
    lines.append("")

    lines.append("2. Model fit assessment and parameter estimation")
    fits = context.get("fits", [])
    if not fits:
        lines.append("   No fits available.")
    for fit in fits:
        if fit.estimates:
            params = ", ".join(f"{e.parameter_name}={e.fitted_value:.4g} (+/-{e.error:.2g})"
                               for e in fit.estimates)
            lines.append(f"   {fit.model_name}: {params}")
            lines.append(f"      RMSE on I and R = {fit.rmse:.4g}; converged = {fit.converged}")
            if fit.rmse < 0.1 * max(1.0, float(max(fit.predicted_I.max(), 1.0))):
                conclusions.append(f"{fit.model_name} reproduces the observed series with small "
                                   "relative error.")
            else:
                conclusions.append(f"{fit.model_name} fit leaves noticeable residual error; "
                                   "the real epidemic is not fully captured by the compartment model.")
        else:
            lines.append(f"   {fit.model_name}: fit failed ({fit.message})")
            conclusions.append(f"{fit.model_name} estimation failed and should be reviewed.")
    lines.append("")

    lines.append("3. Prediction accuracy")
    comparison = context.get("comparison")
    if comparison is None:
        lines.append("   Model comparison not available.")
    else:
        for model, targets in comparison.errors.items():
            for target, err in targets.items():
                lines.append(f"   {model:<22} {target}: MSE={err.mse:.4f}, MAE={err.mae:.4f}")
        if comparison.best_model:
            lines.append(f"   Lowest MSE on active infectious series: {comparison.best_model}")
            conclusions.append(f"Lowest error on I among compared models: {comparison.best_model}.")
    lines.append("")

    lines.append("4. Sensitivity analysis (SEIR, peak infectious count)")
    ranking = context.get("sensitivity_ranking", [])
    if not ranking:
        lines.append("   Sensitivity results not available.")
    for rank, (name, score) in enumerate(ranking, start=1):
        lines.append(f"   {rank}. {name}: mean |elasticity| = {score:.3f}")
    if ranking:
        conclusions.append(f"The peak infectious count is most sensitive to {ranking[0][0]}.")
    lines.append("")

    lines.append("5. Isolation measures (seven-state model)")
    iso = context.get("isolation")
    if iso is None:
        lines.append("   Isolation results not available.")
    else:
        lines.append(f"   Peak infectious without isolation: {iso['peak_I_before']:.1f} "
                     f"(day {iso['peak_day_before']:.0f})")
        lines.append(f"   Peak infectious with isolation:    {iso['peak_I_after']:.1f} "
                     f"(day {iso['peak_day_after']:.0f})")
        lines.append(f"   Share ever exposed without / with isolation: "
                     f"{iso['attack_before']:.4f} / {iso['attack_after']:.4f}")
        if iso["peak_I_after"] < iso["peak_I_before"]:
            conclusions.append("Isolation lowers the peak of infectious individuals.")
        else:
            conclusions.append("Isolation did not lower the infectious peak under these settings.")
    lines.append("")

    lines.append("6. Spatial Brownian-motion model (2500 individuals on a 50 x 50 grid)")
    spatial = context.get("spatial")
    if spatial is None:
        lines.append("   Spatial results not available.")
    else:
        lines.append(f"   Peak infectious with isolation:    {spatial['peak_I_with']:.1f}")
        lines.append(f"   Peak infectious without isolation: {spatial['peak_I_without']:.1f}")
        lines.append(f"   Final recovered with / without:    {spatial['final_R_with']:.0f} / "
                     f"{spatial['final_R_without']:.0f}")
        lines.append(f"   Animation frames written: {spatial['frames']}")
        if spatial["peak_I_with"] < spatial["peak_I_without"]:
            conclusions.append("Isolation inhibits spatial transmission in the agent-based model.")
    lines.append("")

    lines.append("7. Latent-period infectiousness")
    latent = context.get("latent")
    if not latent:
        lines.append("   Latent-period comparison not available.")
    else:
        for level in sorted(latent):
            m = latent[level]
            lines.append(f"   latent infectiousness {level:.2f}: peak I={m['peak_infectious']:.1f}, "
                         f"cumulative infections={m['cumulative_infected']:.1f}")
        if len(latent) > 1:
            levels = sorted(latent)
            if latent[levels[-1]]["peak_infectious"] > latent[levels[0]]["peak_infectious"]:
                conclusions.append("Infectiousness during incubation increases the epidemic peak.")
    lines.append("")

    lines.append("8. Model comparison conclusions")
    classic = context.get("classic", {})
    if classic:
        lines.append(f"   SIR basic reproduction number R0 = {classic.get('sir_R0', float('nan')):.3f}")
        lines.append(f"   SEIR basic reproduction number R0 = {classic.get('seir_R0', float('nan')):.3f}")
    if conclusions:
        for index, text in enumerate(conclusions, start=1):
            lines.append(f"   {index}. {text}")
    else:
        lines.append("   No conclusions could be drawn from the available results.")
    lines.append("")
    write_lines(output_path, lines)
    logger.info("analysis summary written to %s", output_path)
    return AnalysisReport(file_path=output_path, conclusions=" ".join(conclusions))
