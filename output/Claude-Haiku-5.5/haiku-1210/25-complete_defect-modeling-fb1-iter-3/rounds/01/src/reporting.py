"""Text and CSV report writers for result files."""

from pathlib import Path

import numpy as np

from model_evaluation import PredictionMetric


def _write_lines(path, lines):
    """Write text lines to a UTF-8 file, creating parent folders."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def write_parameter_estimation(path, results, source_description):
    """Write fitted parameter values, standard errors and fit quality.

    results: list of EstimationResult objects.
    """
    lines = ["Parameter estimation results", f"Data source: {source_description}", ""]
    for result in results:
        lines.append(f"Model: {result.model}")
        for est in result.estimates:
            lines.append(f"  {est.name}: fitted value = {est.fittedValue:.6g}, "
                         f"standard error = {est.error:.6g}, "
                         f"method = {est.estimationMethod}")
        names = {est.name: est.fittedValue for est in result.estimates}
        if "beta" in names and "gamma" in names and names["gamma"] > 0:
            lines.append(f"  derived R0 = beta/gamma = {names['beta'] / names['gamma']:.4f}")
        lines.append(f"  RMSE of active infectious cases = {result.rmse:.6g}")
        lines.append("")
    _write_lines(path, lines)


def write_model_comparison(path, metrics, observed_description):
    """Write MSE and MAE of each model's predictions, best MSE first."""
    lines = ["Model prediction comparison", f"Observed series: {observed_description}", ""]
    lines.append(f"{'Model':<10}{'MSE':>20}{'MAE':>20}")
    ranked = sorted(metrics.values(), key=lambda m: m.mse)
    for metric in ranked:
        lines.append(f"{metric.model:<10}{metric.mse:>20.6g}{metric.mae:>20.6g}")
    if ranked:
        lines.append("")
        lines.append(f"Most accurate model by MSE: {ranked[0].model}")
    _write_lines(path, lines)


def write_latent_comparison(path, comparison):
    """Write the comparison of SEIR runs with and without latent infectiousness."""
    lines = ["Latent (incubation) period infectiousness comparison", ""]
    for label, metrics in comparison.items():
        lines.append(f"{label} (latent infectivity = {metrics['latent_infectivity']}):")
        lines.append(f"  peak infected = {metrics['peak_infected']:.2f}")
        lines.append(f"  peak day = {metrics['peak_day']}")
        lines.append(f"  final epidemic size = {metrics['final_size']:.2f}")
        lines.append("")
    keys = list(comparison.keys())
    if len(keys) == 2:
        base = comparison[keys[0]]
        other = comparison[keys[1]]
        diff = other["final_size"] - base["final_size"]
        lines.append(f"Change in final epidemic size when latent individuals "
                     f"transmit: {diff:+.2f}")
    _write_lines(path, lines)


def write_sensitivity_summary(path, summary_lines):
    """Write the sensitivity analysis summary text."""
    _write_lines(path, summary_lines)


def write_seir_summary(path, result, population):
    """Write the SEIR simulation summary (data/seir_summary.txt)."""
    infected = result["I"]
    peak_day = int(np.argmax(infected))
    lines = [
        "SEIR model summary",
        f"Population N = {population:.0f}",
        f"Basic reproduction number R0 = beta/gamma = {result['R0_basic']:.4f}",
        f"Peak infectious = {infected[peak_day]:.2f} on day {peak_day}",
        f"Final susceptible = {result['S'][-1]:.2f}",
        f"Final removed = {result['R'][-1]:.2f}",
        f"Final epidemic size = {population - result['S'][-1]:.2f}",
    ]
    _write_lines(path, lines)


def write_spatial_comparison(path, rows):
    """Write the spatial isolation strategy comparison.

    rows: list of dicts with keys name, final_infected, peak_infected, peak_day.
    """
    lines = ["Spatial Brownian model: isolation strategy comparison", ""]
    lines.append(f"{'Strategy':<24}{'Ever infected':>16}{'Peak infected':>16}{'Peak day':>10}")
    for row in rows:
        lines.append(f"{row['name']:<24}{row['final_infected']:>16.1f}"
                     f"{row['peak_infected']:>16.1f}{row['peak_day']:>10d}")
    _write_lines(path, lines)


def write_analysis_summary(path, sections):
    """Write the brief analysis report.

    sections: list of (title, list_of_lines).
    """
    lines = ["Analysis summary: Markov chain and Brownian motion epidemic models", ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    _write_lines(path, lines)


def format_metric_lines(metrics):
    """Format PredictionMetric objects as text lines."""
    return [f"{m.model}: MSE = {m.mse:.6g}, MAE = {m.mae:.6g}" for m in metrics.values()
            if isinstance(m, PredictionMetric)]
