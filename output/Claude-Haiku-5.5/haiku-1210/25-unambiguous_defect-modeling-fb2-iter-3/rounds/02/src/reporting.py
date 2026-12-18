"""Text and CSV report writers for results and the analysis summary."""

from datetime import datetime
from pathlib import Path

import numpy as np


def write_lines(path, lines):
    """Write a list of lines to a UTF-8 text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(path)


def seir_summary_lines(result, population):
    """Human-readable summary lines for an SEIR simulation."""
    i_vals = np.asarray(result["I"])
    peak = int(np.argmax(i_vals))
    return [
        "SEIR model summary",
        f"Population N: {population:g}",
        f"Basic reproduction number R0: {result['R0_basic']:.4f}",
        f"Peak infectious: {i_vals[peak]:.2f} on day {peak}",
        f"Peak exposed: {np.max(result['E']):.2f} on day "
        f"{int(np.argmax(result['E']))}",
        f"Final recovered: {result['R'][-1]:.2f}",
        f"Final susceptible: {result['S'][-1]:.2f}",
        f"Total ever infected: {population - result['S'][-1]:.2f}",
    ]


def write_seir_summary(path, result, population):
    """Write the SEIR summary to a text file."""
    return write_lines(path, seir_summary_lines(result, population))


def parameter_estimation_lines(fits, population, method):
    """Lines describing fitted parameters, errors and fit quality."""
    lines = [
        "Parameter estimation results",
        f"Population N: {population:g}",
        f"Algorithm: {method}",
        "",
    ]
    if not fits:
        lines.append("No model could be fitted.")
    for name, result in fits.items():
        lines.append(f"Model: {name}")
        lines.append(f"  converged: {result.converged}")
        lines.append(f"  RMSE (infectious): {result.rmse:.4f}")
        for est in result.estimates:
            lines.append(
                f"  {est.parameter_name} = {est.fitted_value:.6g} "
                f"+/- {est.estimation_error:.3g}"
            )
        lines.append("")
    return lines


def write_parameter_estimation(path, fits, population, method):
    """Write parameter estimation results (values and errors)."""
    return write_lines(
        path, parameter_estimation_lines(fits, population, method)
    )


def model_comparison_lines(metrics):
    """Lines comparing prediction accuracy; best model per target."""
    lines = [
        "Model prediction comparison",
        f"{'model':<8}{'target':<8}{'MSE':>16}{'MAE':>16}",
    ]
    for metric in metrics:
        lines.append(
            f"{metric.model_name:<8}{metric.target:<8}"
            f"{metric.mse:>16.4f}{metric.mae:>16.4f}"
        )
    lines.append("")
    for target in sorted({m.target for m in metrics}):
        subset = [m for m in metrics if m.target == target]
        if subset:
            best = min(subset, key=lambda m: m.mse)
            lines.append(
                f"Best model for {target} (lowest MSE): {best.model_name}"
            )
    return lines


def write_model_comparison(path, metrics):
    """Write the model comparison table to a text file."""
    return write_lines(path, model_comparison_lines(metrics))


def sensitivity_summary_lines(rows, elasticities):
    """Lines summarising the sensitivity analysis."""
    lines = [
        "Sensitivity analysis summary (SEIR model)",
        "Output metric: peak infectious count",
        "Elasticity = relative change of peak / relative change of parameter",
        "",
    ]
    for name, value in elasticities.items():
        lines.append(f"  {name}: elasticity = {value:.4f}")
    lines.append("")
    lines.append("Rows (parameter, variation %, R0, peak I, final R):")
    for row in rows:
        lines.append(
            f"  {row['parameter']:<9} {row['variation_percent']:>7.1f} "
            f"{row['R0_basic']:>8.4f} {row['peak_infected']:>12.2f} "
            f"{row['final_recovered']:>12.2f}"
        )
    return lines


def write_sensitivity_summary(path, rows, elasticities):
    """Write the sensitivity summary text file."""
    return write_lines(path, sensitivity_summary_lines(rows, elasticities))


def latent_period_lines(rows):
    """Lines comparing SEIR runs with and without latent infectiousness."""
    lines = ["Latent-period infectiousness comparison (SEIR model)", ""]
    for row in rows:
        lines.append(f"Scenario: {row['scenario']} (epsilon={row['epsilon']})")
        lines.append(f"  R0 basic: {row['R0_basic']:.4f}")
        lines.append(f"  peak infectious: {row['peak_infected']:.2f} "
                     f"on day {row['peak_day']:.0f}")
        lines.append(f"  final recovered: {row['final_recovered']:.2f}")
        lines.append(f"  total ever infected: "
                     f"{row['total_ever_infected']:.2f}")
        lines.append("")
    if len(rows) == 2:
        diff = rows[1]["peak_infected"] - rows[0]["peak_infected"]
        lines.append(
            f"Peak difference (with - without): {diff:.2f} individuals"
        )
    return lines


def write_latent_period_comparison(path, rows):
    """Write the latent-period comparison file."""
    return write_lines(path, latent_period_lines(rows))


def write_analysis_summary(path, sections):
    """Write the analysis summary report.

    Parameters
    ----------
    sections : list of (str, list of str)
        Section title and its lines, in report order.
    """
    lines = [
        "Analysis summary",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        "",
    ]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    return write_lines(path, lines)
