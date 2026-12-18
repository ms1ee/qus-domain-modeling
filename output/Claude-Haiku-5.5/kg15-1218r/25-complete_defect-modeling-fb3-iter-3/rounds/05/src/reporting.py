"""Text and CSV writers for estimation, evaluation, sensitivity and the report."""

from __future__ import annotations

import os
from typing import Dict, List, Mapping, Optional, Sequence

import numpy as np
import pandas as pd

from model_evaluation import (LatentPeriodComparison, PredictionErrorMetric,
                              SensitivityResult)
from parameter_estimation import FitOutcome
from validation import ValidationResult


def _write_lines(path: str, lines: Sequence[str]) -> None:
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def write_seir_summary(path: str, model, result: Mapping[str, object]) -> None:
    """Summary of the classic SEIR run."""
    infected = np.asarray(result["I"])
    peak_day = int(np.argmax(infected))
    lines = [
        "SEIR model summary",
        "==================",
        f"Total population N: {model.N}",
        f"Transmission rate beta: {model.beta}",
        f"Incubation-to-infection rate sigma: {model.sigma}",
        f"Recovery rate gamma: {model.gamma}",
        f"Simulated days: {model.days}",
        f"Infectious during latent period: {model.infectious_during_latent}",
        f"Basic reproduction number R0 = beta/gamma: {float(result['R0_basic']):.4f}",
        f"Peak infectious count: {infected[peak_day]:.4f} on day {peak_day}",
        f"Peak exposed count: {float(np.max(result['E'])):.4f}",
        f"Final recovered count: {float(result['R'][-1]):.4f}",
        f"Final susceptible count: {float(result['S'][-1]):.4f}",
    ]
    _write_lines(path, lines)


def write_parameter_estimation(path: str, fits: Mapping[str, FitOutcome]) -> None:
    """Fitted parameter values and standard errors for each model."""
    lines = [
        "Parameter estimation results",
        "Method: least squares (scipy.optimize.least_squares, trf)",
        "Data: daily compartments from output/data (Hubei Province)",
        "error = standard error from the Gauss-Newton covariance estimate",
        "",
    ]
    for name in ("SI", "SIR", "SEIR"):
        if name not in fits:
            lines.append(f"Model: {name}: not fitted (see log)")
            lines.append("")
            continue
        fit = fits[name]
        lines.append(f"Model: {name}")
        lines.append(f"  converged: {fit.converged}")
        lines.append(f"  RMSE on infectious count: {fit.rmse:.4f}")
        lines.append(f"  optimiser message: {fit.message}")
        for result in fit.results:
            lines.append(f"  {result.parameter_name} = {result.fitted_value:.6g}"
                         f"  error = {result.error:.6g}")
        lines.append("")
    _write_lines(path, lines)


def _best_out_of_sample(metrics: Sequence[PredictionErrorMetric]) -> Optional[PredictionErrorMetric]:
    candidates = [m for m in metrics if "out-of-sample" in m.model_name]
    if not candidates:
        return None
    return min(candidates, key=lambda m: m.mse)


def write_model_comparison(path: str, metrics: Sequence[PredictionErrorMetric]) -> None:
    """MSE and MAE table with a short comparison conclusion."""
    lines = [
        "Model prediction error comparison",
        "Metric target: daily infectious (active case) series",
        "",
        f"{'Model':<34}{'MSE':>18}{'MAE':>16}",
    ]
    for metric in metrics:
        lines.append(f"{metric.model_name:<34}{metric.mse:>18.4f}{metric.mae:>16.4f}")
    best = _best_out_of_sample(metrics)
    lines.append("")
    if best is None:
        lines.append("Conclusion: no out-of-sample results available.")
    else:
        lines.append(f"Conclusion: lowest out-of-sample MSE is {best.model_name} "
                     f"(MSE {best.mse:.4f}, MAE {best.mae:.4f}).")
    _write_lines(path, lines)


def write_sensitivity_csv(path: str, results: Sequence[SensitivityResult]) -> None:
    """One-at-a-time sensitivity results as CSV."""
    rows = [{
        "model": r.model_name,
        "parameter": r.parameter_name,
        "parameter_value": r.parameter_value,
        "perturbation_percent": r.perturbation_percent,
        "peak_infected": r.peak_infected,
        "final_recovered": r.final_recovered,
    } for r in results]
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    pd.DataFrame(rows).to_csv(path, index=False, float_format="%.6f")


def write_sensitivity_summary(path: str, elasticities: Sequence[Dict[str, float]]) -> None:
    """Elasticities of peak infection and final size, ranked by influence."""
    lines = [
        "Sensitivity analysis summary",
        "elasticity = relative change of output / relative change of parameter",
        "(central difference, +/-10% perturbation)",
        "",
        f"{'Model':<8}{'Parameter':<12}{'Peak elasticity':>18}{'Final-size elasticity':>24}",
    ]
    ranked = sorted(elasticities,
                    key=lambda row: -abs(row["elasticity_peak"])
                    if not np.isnan(row["elasticity_peak"]) else 0.0)
    for row in ranked:
        lines.append(f"{row['model']:<8}{row['parameter']:<12}"
                     f"{row['elasticity_peak']:>18.4f}{row['elasticity_final']:>24.4f}")
    if ranked:
        top = ranked[0]
        lines.append("")
        lines.append(f"Most influential parameter on peak infection: "
                     f"{top['model']} {top['parameter']}")
    _write_lines(path, lines)


def write_latent_period_comparison(path: str,
                                   comparisons: Sequence[LatentPeriodComparison]) -> None:
    """With versus without infectiousness during the latent period."""
    lines = [
        "Latent-period infectiousness comparison (SEIR)",
        "",
        f"{'Scenario':<34}{'Latent infectious':>20}{'Peak I':>14}{'Peak day':>10}"
        f"{'Final R':>14}",
    ]
    for comp in comparisons:
        lines.append(f"{comp.scenario:<34}{str(comp.infectious_during_latent):>20}"
                     f"{comp.peak_infected:>14.4f}{comp.peak_day:>10d}"
                     f"{comp.final_recovered:>14.4f}")
    _write_lines(path, lines)


def write_analysis_report(path: str,
                          data_checks: Sequence[ValidationResult],
                          fits: Mapping[str, FitOutcome],
                          metrics: Sequence[PredictionErrorMetric],
                          elasticities: Sequence[Dict[str, float]],
                          latent: Sequence[LatentPeriodComparison],
                          isolation_lines: Sequence[str],
                          spatial_lines: Sequence[str],
                          stage_status: Mapping[str, str]) -> None:
    """Brief analysis summary covering fit, estimation, errors, sensitivity and comparisons."""
    lines: List[str] = ["Analysis summary", "================", ""]
    lines.append("1. Stage status")
    for stage, status in stage_status.items():
        lines.append(f"   {stage}: {status}")
    lines.append("")
    lines.append("2. Data validation")
    if not data_checks:
        lines.append("   no validation results available")
    for check in data_checks:
        flag = "PASS" if check.passed else "FAIL"
        lines.append(f"   [{flag}] {check.check_name}: {check.message}")
    lines.append("")
    lines.append("3. Model fit assessment and parameter estimation")
    if not fits:
        lines.append("   no model was fitted")
    for name, fit in fits.items():
        lines.append(f"   {name}: RMSE on infectious count {fit.rmse:.2f}, "
                     f"converged={fit.converged}")
        for result in fit.results:
            lines.append(f"      {result.parameter_name} = {result.fitted_value:.6g} "
                         f"(error {result.error:.3g})")
    lines.append("")
    lines.append("4. Prediction accuracy")
    if not metrics:
        lines.append("   no prediction metrics available")
    for metric in metrics:
        lines.append(f"   {metric.model_name}: MSE {metric.mse:.2f}, MAE {metric.mae:.2f}")
    best = _best_out_of_sample(metrics)
    if best is not None:
        lines.append(f"   Best out-of-sample model: {best.model_name}")
    lines.append("")
    lines.append("5. Sensitivity analysis")
    if not elasticities:
        lines.append("   no sensitivity results available")
    for row in elasticities:
        lines.append(f"   {row['model']} {row['parameter']}: peak elasticity "
                     f"{row['elasticity_peak']:.3f}, final-size elasticity "
                     f"{row['elasticity_final']:.3f}")
    lines.append("")
    lines.append("6. Latent-period infectiousness")
    if not latent:
        lines.append("   no latent-period results available")
    for comp in latent:
        lines.append(f"   {comp.scenario}, latent infectious={comp.infectious_during_latent}: "
                     f"peak I {comp.peak_infected:.2f} (day {comp.peak_day}), "
                     f"final R {comp.final_recovered:.2f}")
    lines.append("")
    lines.append("7. Isolation mechanism")
    lines.extend(f"   {text}" for text in (isolation_lines or ["no isolation results available"]))
    lines.append("")
    lines.append("8. Spatial Brownian transmission")
    lines.extend(f"   {text}" for text in (spatial_lines or ["no spatial results available"]))
    lines.append("")
    _write_lines(path, lines)
