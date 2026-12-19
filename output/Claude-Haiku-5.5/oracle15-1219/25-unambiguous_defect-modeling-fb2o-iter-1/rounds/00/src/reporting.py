"""Text report writers for estimation, evaluation, sensitivity and the final summary."""
from __future__ import annotations

import logging
import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Sequence

import numpy as np

logger = logging.getLogger(__name__)


def write_text(path, lines: Iterable[str]) -> Path:
    """Write lines to a UTF-8 text file (creating parent directories)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    logger.info("Wrote %s", path)
    return path


def write_seir_summary(path, result: Mapping[str, Any], model) -> Path:
    """Summary of a classic SEIR run (peak, final values, R0)."""
    infectious = np.asarray(result["I"])
    peak_idx = int(np.argmax(infectious))
    lines = [
        "SEIR MODEL SUMMARY",
        "=" * 50,
        f"Total population N: {model.N}",
        f"Simulation days: {model.days}",
        f"Basic reproduction number R0: {float(result['R0_basic']):.4f}",
        f"Peak infectious: {infectious[peak_idx]:.2f} on day {peak_idx}",
        f"Final susceptible: {result['S'][-1]:.2f}",
        f"Final exposed: {result['E'][-1]:.4f}",
        f"Final infectious: {result['I'][-1]:.4f}",
        f"Final recovered: {result['R'][-1]:.2f}",
    ]
    return write_text(path, lines)


def write_parameter_estimation(path, outcomes: Sequence[Any],
                               data_info: Mapping[str, Any] | None = None) -> Path:
    """Fitted parameter values, standard errors and fit quality."""
    lines = ["PARAMETER ESTIMATION RESULTS", "=" * 60]
    if data_info:
        lines += [
            f"Source file: {data_info.get('source', 'n/a')}",
            f"Observations (days): {data_info.get('rows', 'n/a')}",
            f"Population N: {data_info.get('population', 'n/a')}",
            "",
        ]
    for outcome in outcomes:
        lines += [
            f"Model: {outcome.model_name}",
            f"Algorithm: {outcome.method}",
            f"Converged: {outcome.success}",
            f"RMSE (cases): {outcome.rmse:.4f}",
            f"{'Parameter':<12}{'Fitted value':>16}{'Std. error':>16}{'Relative error (%)':>22}",
        ]
        for res in outcome.results:
            rel = abs(res.error / res.fitted_value) * 100.0 if res.fitted_value else math.nan
            lines.append(f"{res.parameter_name:<12}{res.fitted_value:>16.6g}"
                         f"{res.error:>16.6g}{rel:>22.3f}")
        params = outcome.parameters
        if "beta" in params and "gamma" in params and params["gamma"] > 0:
            lines.append(f"Estimated R0 (beta/gamma): {params['beta'] / params['gamma']:.4f}")
        for note in outcome.notes:
            lines.append(f"Note: {note}")
        lines.append("")
    return write_text(path, lines)


def write_model_comparison(path, evaluations: Sequence[Any]) -> Path:
    """Table of MSE and MAE for each model and target."""
    lines = ["MODEL PREDICTION COMPARISON", "=" * 60,
             f"{'Model':<22}{'Target':<14}{'MSE':>18}{'MAE':>18}"]
    for ev in evaluations:
        lines.append(f"{ev.model:<22}{ev.target:<14}{ev.mean_squared_error:>18.4f}"
                     f"{ev.mean_absolute_error:>18.4f}")
    infectious = [ev for ev in evaluations if ev.target == "infectious"]
    if infectious:
        best = min(infectious, key=lambda ev: ev.mean_absolute_error)
        lines += ["", f"Best model on infectious cases (lowest MAE): {best.model}"]
    return write_text(path, lines)


def write_latent_comparison(path, rows: Sequence[Mapping[str, Any]]) -> Path:
    """Comparison of SEIR models with and without latent-period infectiousness."""
    lines = ["LATENT-PERIOD INFECTIOUSNESS COMPARISON", "=" * 60]
    for row in rows:
        lines += [
            f"Scenario: {row['scenario']}",
            f"  latent infectiousness k: {row['latent_infectiousness']:.3f}",
            f"  basic reproduction number R0: {row['basic_reproduction_number']:.4f}",
            f"  peak infectious: {row['peak_infectious']:.2f} on day {row['peak_day']:.0f}",
            f"  final size: {100 * row['final_size_fraction']:.2f}%",
            f"  final recovered: {row['final_recovered']:.2f}",
            "",
        ]
    return write_text(path, lines)


def write_sensitivity_summary(path, lines: Sequence[str]) -> Path:
    """Sensitivity analysis summary text."""
    return write_text(path, ["SENSITIVITY ANALYSIS SUMMARY", "=" * 60, *lines])


def write_spatial_strategies(path, rows: Sequence[Mapping[str, Any]]) -> Path:
    """Spatial isolation strategy comparison."""
    lines = ["SPATIAL ISOLATION STRATEGY COMPARISON", "=" * 60]
    for row in rows:
        lines += [
            f"Strategy: {row['strategy']}",
            f"  exposed isolation rate v1: {row['exposed_isolation_rate']:.4f}",
            f"  infectious isolation rate v2: {row['infectious_isolation_rate']:.4f}",
            f"  mean peak infectious: {row['mean_peak_infectious']:.2f} "
            f"(day {row['mean_peak_day']:.1f})",
            f"  mean attack rate: {100 * row['mean_attack_rate']:.2f}%",
            f"  mean maximum isolated: {row['mean_max_isolated']:.1f}",
            f"  runs averaged: {row['runs']}",
            "",
        ]
    return write_text(path, lines)


def build_analysis_summary(context: Mapping[str, Any]) -> List[str]:
    """Assemble the analysis report from the results collected by the pipeline."""
    lines: List[str] = [
        "ANALYSIS SUMMARY",
        "=" * 60,
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
    ]

    def section(title: str) -> None:
        lines.extend(["", title, "-" * len(title)])

    section("1. Data and model fit assessment")
    data_info = context.get("data_info")
    if data_info:
        lines.append(f"Records used: {data_info['rows']} daily observations "
                     f"from {data_info['source']}")
        lines.append(f"Source columns mapped: {', '.join(data_info['mapping'])}")
    else:
        lines.append("Real data not available; data-based sections are skipped.")
    for outcome in context.get("estimation", []) or []:
        lines.append(f"{outcome.model_name} fit: RMSE = {outcome.rmse:.2f} cases, "
                     f"converged = {outcome.success}, algorithm = {outcome.method}")

    section("2. Parameter estimation results")
    estimates = context.get("estimation", []) or []
    if not estimates:
        lines.append("No estimation results available.")
    for outcome in estimates:
        for res in outcome.results:
            lines.append(f"{outcome.model_name} {res.parameter_name} = {res.fitted_value:.6g} "
                         f"(standard error {res.error:.3g})")
        params = outcome.parameters
        if "beta" in params and "gamma" in params and params["gamma"] > 0:
            lines.append(f"{outcome.model_name} estimated R0 = "
                         f"{params['beta'] / params['gamma']:.3f}")

    section("3. Prediction accuracy")
    evaluations = context.get("evaluations", []) or []
    if not evaluations:
        lines.append("No prediction evaluation available.")
    for ev in evaluations:
        lines.append(f"{ev.model} [{ev.target}]: MSE = {ev.mean_squared_error:.2f}, "
                     f"MAE = {ev.mean_absolute_error:.2f}")

    section("4. Sensitivity analysis results")
    sens = context.get("sensitivity_lines") or ["Not available."]
    lines.extend(sens)

    section("5. Model comparison conclusions")
    infectious = [ev for ev in evaluations if ev.target == "infectious"]
    if infectious:
        best = min(infectious, key=lambda ev: ev.mean_absolute_error)
        lines.append(f"Lowest MAE for infectious cases: {best.model} "
                     f"(MAE = {best.mean_absolute_error:.2f}).")
    classic = context.get("classic") or {}
    if classic:
        lines.append(f"Classic models: SIR R0 = {classic.get('sir_R0', float('nan')):.3f}, "
                     f"SEIR R0 = {classic.get('seir_R0', float('nan')):.3f}.")

    section("6. Isolation and spatial analysis")
    iso = context.get("isolation")
    if iso:
        lines.append(f"Peak infectious without isolation: {iso['peak_baseline']:.1f}")
        lines.append(f"Peak infectious with isolation: {iso['peak_isolated']:.1f} "
                     f"(reduction {iso['reduction_pct']:.2f}%)")
    else:
        lines.append("Isolation model results not available.")
    for row in context.get("spatial_rows", []) or []:
        lines.append(f"Spatial {row['strategy']}: mean peak infectious = "
                     f"{row['mean_peak_infectious']:.1f}, mean attack rate = "
                     f"{100 * row['mean_attack_rate']:.2f}%")

    section("7. Latent-period infectiousness")
    latent = context.get("latent_rows") or []
    if latent:
        for row in latent:
            lines.append(f"{row['scenario']}: R0 = {row['basic_reproduction_number']:.3f}, "
                         f"peak infectious = {row['peak_infectious']:.1f}")
    else:
        lines.append("Latent-period comparison not available.")

    section("8. Validation and error handling")
    for note in context.get("edge_cases", []) or []:
        lines.append(f"Invalid-parameter handling: {note}")
    failed = context.get("failed_stages", []) or []
    lines.append("Failed stages: " + (", ".join(failed) if failed else "none"))
    return lines
