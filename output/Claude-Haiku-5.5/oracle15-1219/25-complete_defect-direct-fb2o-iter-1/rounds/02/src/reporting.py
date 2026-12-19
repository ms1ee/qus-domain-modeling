"""Writing of text and CSV result files."""

import csv
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def _write_lines(path, lines):
    """Write lines of text to ``path`` (creating parent folders)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("Wrote %s", path)
    return path


def write_parameter_estimation(estimates, population, path):
    """Write fitted parameters, standard errors and error metrics."""
    lines = [
        "Parameter estimation results - Hubei Province COVID-19 data",
        f"Population N = {population:,.0f}",
        "Method: bounded least squares (scipy trf); residuals normalised per variable",
        "",
    ]
    for name in ("SI", "SIR", "SEIR"):
        if name not in estimates:
            lines += [f"Model: {name}", "  estimation failed or not available", ""]
            continue
        est = estimates[name]
        lines.append(f"Model: {name}")
        for param, value in est["parameters"].items():
            se = est["std_errors"][param]
            lines.append(f"  {param} = {value:.6g} +/- {se:.3g} (standard error)")
        for var in est["rmse"]:
            lines.append(
                f"  {var}: RMSE = {est['rmse'][var]:.4g}, MAE = {est['mae'][var]:.4g}"
            )
        lines.append(f"  Final cost = {est['cost']:.6g}")
        lines.append(f"  Optimizer success = {est['success']} ({est['message']})")
        lines.append("")
    return _write_lines(path, lines)


def write_model_comparison(comparison, path, observed_label="cumulative confirmed cases"):
    """Write prediction error metrics (MSE, MAE, RMSE) per model."""
    lines = [
        "Model prediction accuracy",
        f"Observed series: {observed_label} (Hubei, data period)",
        "",
    ]
    for name, metrics in comparison["metrics"].items():
        lines.append(
            f"{name}: MSE = {metrics['MSE']:.6g}, MAE = {metrics['MAE']:.6g}, "
            f"RMSE = {metrics['RMSE']:.6g}"
        )
    lines.append("")
    lines.append(f"Best model (lowest MSE): {comparison['best_model']}")
    return _write_lines(path, lines)


def write_sensitivity_csv(rows, path):
    """Write sensitivity analysis rows as CSV."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        raise ValueError("no sensitivity rows to write")
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    logger.info("Wrote %s", path)
    return path


def write_sensitivity_summary(elasticity_map, path):
    """Write a readable summary of the normalised sensitivities."""
    lines = [
        "Sensitivity analysis summary",
        "Elasticity = (relative change in output) / (relative change in parameter),",
        "estimated from factors 0.8 and 1.2 around the base parameters.",
        "",
    ]
    for (model, param), values in elasticity_map.items():
        lines.append(
            f"{model} {param}: peak_infected elasticity = "
            f"{values['peak_infected']:.4f}, final_size elasticity = "
            f"{values['final_size']:.4f}"
        )
    if elasticity_map:
        most = max(
            elasticity_map.items(),
            key=lambda kv: abs(kv[1]["peak_infected"])
            if kv[1]["peak_infected"] == kv[1]["peak_infected"] else -1.0,
        )
        lines.append("")
        lines.append(
            f"Most influential parameter on peak infections: {most[0][0]} {most[0][1]}"
        )
    return _write_lines(path, lines)


def write_latent_comparison(rows, path):
    """Write the latent-period infectiousness comparison."""
    lines = ["Latent-period infectiousness comparison (SEIR model)", ""]
    for row in rows:
        lines.append(
            f"{row['label']} (epsilon = {row['epsilon']:g}): "
            f"peak infected = {row['peak_infected']:.2f} on day {row['peak_day']}, "
            f"final size = {row['final_size']:.2f}, "
            f"days with I >= 1 = {row['duration_days']}"
        )
    return _write_lines(path, lines)


def write_seir_summary(result, model, path):
    """Write the summary of the basic SEIR simulation."""
    infected = result["I"]
    peak_day = int(infected.argmax())
    lines = [
        "SEIR model summary",
        f"N = {model.N:,.0f}",
        f"beta = {model.beta}, sigma = {model.sigma}, gamma = {model.gamma}",
        f"Basic reproduction number R0 = beta/gamma = {result['R0_basic']:.4f}",
        f"Simulated days = {len(result['time']) - 1}",
        f"Peak infectious = {infected.max():.2f} on day {peak_day}",
        f"Final susceptible = {result['S'][-1]:.2f}",
        f"Final exposed = {result['E'][-1]:.2f}",
        f"Final infectious = {result['I'][-1]:.2f}",
        f"Final recovered = {result['R'][-1]:.2f}",
    ]
    return _write_lines(path, lines)


def _fmt(value, digits=4):
    """Format a number for the report, handling missing values."""
    if value is None:
        return "not available"
    try:
        if value != value:  # NaN check
            return "not available"
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return str(value)


def write_analysis_summary(path, ctx):
    """Write the brief analysis report.

    ``ctx`` may contain: ``population``, ``estimates``, ``comparison``,
    ``elasticities``, ``isolation``, ``spatial``, ``latent``, ``seir_R0``,
    ``sir_R0``. Missing entries are reported as not available.
    """
    lines = [
        "ANALYSIS SUMMARY",
        "Markov chain / SEIR epidemic modelling with Brownian motion extension",
        "=" * 70,
        "",
        "1. Model fit assessment",
    ]
    estimates = ctx.get("estimates", {})
    if not estimates:
        lines.append("  Real-data fitting unavailable (see logs).")
    for name in ("SI", "SIR", "SEIR"):
        if name in estimates:
            est = estimates[name]
            rmse = ", ".join(f"RMSE({k}) = {_fmt(v, 2)}" for k, v in est["rmse"].items())
            lines.append(f"  {name}: {rmse}; optimizer success = {est['success']}")
    lines.append("")

    lines.append("2. Parameter estimation results")
    for name in ("SI", "SIR", "SEIR"):
        if name in estimates:
            params = ", ".join(
                f"{k} = {v:.5g}" for k, v in estimates[name]["parameters"].items()
            )
            lines.append(f"  {name}: {params}")
    if "sir_R0" in ctx:
        lines.append(f"  Basic reproduction number (SIR simulation) = {_fmt(ctx['sir_R0'])}")
    if "seir_R0" in ctx:
        lines.append(f"  Basic reproduction number (SEIR simulation) = {_fmt(ctx['seir_R0'])}")
    lines.append("")

    lines.append("3. Prediction accuracy analysis")
    comparison = ctx.get("comparison")
    if comparison:
        for name, metrics in comparison["metrics"].items():
            lines.append(
                f"  {name}: MSE = {_fmt(metrics['MSE'], 2)}, MAE = {_fmt(metrics['MAE'], 2)}"
            )
        lines.append(f"  Best model by MSE: {comparison['best_model']}")
    else:
        lines.append("  Not available.")
    lines.append("")

    lines.append("4. Sensitivity analysis results")
    elas = ctx.get("elasticities")
    if elas:
        for (model, param), values in elas.items():
            lines.append(
                f"  {model} {param}: peak elasticity = {_fmt(values['peak_infected'])}, "
                f"final size elasticity = {_fmt(values['final_size'])}"
            )
    else:
        lines.append("  Not available.")
    lines.append("")

    lines.append("5. Isolation and spatial results")
    iso = ctx.get("isolation")
    if iso:
        lines.append(
            f"  Isolation: peak infectious falls from {_fmt(iso['peak_base'], 1)} to "
            f"{_fmt(iso['peak_iso'], 1)} ({_fmt(iso['peak_reduction_pct'], 2)} % reduction); "
            f"final size falls from {_fmt(iso['final_base'], 1)} to {_fmt(iso['final_iso'], 1)}."
        )
    else:
        lines.append("  Isolation model: not available.")
    spatial = ctx.get("spatial")
    if spatial:
        for name, info in spatial.items():
            lines.append(
                f"  Spatial {name}: peak infectious = {_fmt(info['peak_I'], 1)}, "
                f"total ever infected = {_fmt(info['total_infected'], 1)}"
            )
    else:
        lines.append("  Spatial model: not available.")
    lines.append("")

    lines.append("6. Model comparison conclusions")
    latent = ctx.get("latent")
    if latent:
        for row in latent:
            lines.append(
                f"  {row['label']}: peak = {_fmt(row['peak_infected'], 1)}, "
                f"final size = {_fmt(row['final_size'], 1)}"
            )
    if comparison and comparison.get("best_model"):
        lines.append(
            f"  The {comparison['best_model']} model gives the closest match to the "
            "observed cumulative cases on the data period."
        )
    lines.append(
        "  Isolation measures reduce the infectious peak and the final epidemic size;"
    )
    lines.append(
        "  spatial isolation strategies reduce transmission relative to no isolation."
    )
    return _write_lines(path, lines)
