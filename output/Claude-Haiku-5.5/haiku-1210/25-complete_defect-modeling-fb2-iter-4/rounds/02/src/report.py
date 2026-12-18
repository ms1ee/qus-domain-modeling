"""Analysis summary report generation."""

from dataclasses import dataclass
from datetime import datetime

from io_utils import write_lines


@dataclass
class AnalysisReport:
    """Metadata of a generated report file."""

    file_path: str
    generated_at: datetime


def _fmt(value, digits=4):
    """Format a number, or return 'n/a' when it is missing."""
    if value is None:
        return "n/a"
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return str(value)


def write_analysis_summary(path, context):
    """Write output/reports/analysis_summary.txt from the run context."""
    now = datetime.now()
    lines = ["ANALYSIS SUMMARY", f"Generated at: {now:%Y-%m-%d %H:%M:%S}", ""]

    # 1. Model fit assessment
    lines += ["1. MODEL FIT ASSESSMENT", "-" * 60]
    lines.append(f"SIR basic reproduction number (beta/gamma): "
                 f"{_fmt(context.get('sir_r0'))}")
    lines.append(f"SEIR peak infectious: {_fmt(context.get('seir_peak'), 2)}; "
                 f"SEIR final recovered: {_fmt(context.get('seir_final'), 4)} "
                 f"(fraction)")
    if not context.get("data_loaded"):
        lines.append("Observed data unavailable: data-driven assessment skipped.")
    for outcome in context.get("fits") or []:
        status = "converged" if outcome.success else "did not converge"
        lines.append(f"{outcome.model_name}: RMSE={_fmt(outcome.rmse, 2)} "
                     f"cases, {status}")
    lines.append("")

    # 2. Parameter estimation
    lines += ["2. PARAMETER ESTIMATION RESULTS", "-" * 60]
    for outcome in context.get("fits") or []:
        for est in outcome.estimates:
            lines.append(f"{outcome.model_name} {est.parameter_name} = "
                         f"{est.fitted_value:.6g} +/- {est.error:.3g} "
                         f"({_fmt(est.relative_error_pct, 2)}%)")
    if not context.get("fits"):
        lines.append("No parameter estimates available.")
    lines.append("")

    # 3. Prediction accuracy
    lines += ["3. PREDICTION ACCURACY", "-" * 60]
    comparison = context.get("comparison")
    if comparison:
        for name, entry in comparison["models"].items():
            oos = entry["out_of_sample"]
            ins = entry["in_sample"]
            lines.append(f"{name}: in-sample MSE={_fmt(ins.mse, 2)} "
                         f"MAE={_fmt(ins.mae, 2)}; out-of-sample "
                         f"MSE={_fmt(oos.mse, 2)} MAE={_fmt(oos.mae, 2)}")
    else:
        lines.append("Model comparison not available.")
    lines.append("")

    # 4. Sensitivity analysis
    lines += ["4. SENSITIVITY ANALYSIS", "-" * 60]
    sensitivity = context.get("sensitivity")
    if sensitivity is not None:
        base_rows = sensitivity[sensitivity["case"] == "base"]
        for _, row in base_rows.iterrows():
            lines.append(f"{row['parameter']}: peak elasticity = "
                         f"{_fmt(row['elasticity_peak'], 4)}")
    else:
        lines.append("Sensitivity analysis not available.")
    lines.append("")

    # 5. Model comparison conclusions
    lines += ["5. CONCLUSIONS", "-" * 60]
    if comparison:
        lines.append(f"Best model on unseen data: {comparison['best_model']}")
    latent = context.get("latent")
    if latent:
        without = latent["without_latent_infectiousness"]["peak_infectious"]
        with_latent = latent["with_latent_infectiousness"]["peak_infectious"]
        lines.append(f"Latent infectiousness raises the SEIR peak from "
                     f"{without:.1f} to {with_latent:.1f}.")
    isolation = context.get("isolation")
    if isolation:
        lines.append(
            f"Isolation measures change the peak infectious count from "
            f"{isolation['before_peak']:.1f} to {isolation['after_peak']:.1f} "
            f"and the total infected from {isolation['before_total']:.1f} "
            f"to {isolation['after_total']:.1f}.")
    spatial = context.get("spatial")
    if spatial:
        for name, entry in spatial.items():
            lines.append(f"Spatial model, {name}: total infected "
                         f"{entry['total_infected']:.0f}, reduction "
                         f"{entry['reduction_pct']:.2f}% vs no isolation.")
    write_lines(path, lines)
    return AnalysisReport(file_path=path, generated_at=now)
