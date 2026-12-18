"""Writers for the text, CSV and JSON result files described in the PRD."""
from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Sequence

import numpy as np
import pandas as pd


def _prepare(path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _write_lines(path, lines: Iterable[str]) -> str:
    target = _prepare(path)
    with target.open("w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(target)


def save_json(path, obj) -> str:
    """Write an object as indented JSON."""
    target = _prepare(path)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, ensure_ascii=False, default=str)
    return str(target)


def write_parameter_estimation(path, fits: Mapping[str, Sequence], best: Mapping[str, object], population: float) -> str:
    """Parameter estimates (best per model) and all method results with standard errors."""
    lines = [
        "Parameter estimation results (Hubei Province COVID-19 data)",
        f"Population N = {population:,.0f}",
        "Fitted on infectious (I) and recovered (R) curves; errors are standard errors (Jacobian).",
        "",
        "=== Best fit per model ===",
    ]
    for name, fit in best.items():
        lines.append(f"{name} (method: {fit.method})")
        for param, value in fit.parameters.items():
            lines.append(f"  {param} = {value:.6f} +/- {fit.standardErrors[param]:.6f}")
        if "beta" in fit.parameters and "gamma" in fit.parameters and fit.parameters["gamma"] > 0:
            lines.append(f"  R0 = beta/gamma = {fit.parameters['beta'] / fit.parameters['gamma']:.4f}")
        if "beta_eff" in fit.parameters and "gamma" in fit.parameters and fit.parameters["gamma"] > 0:
            lines.append(f"  R0 = beta_eff/gamma = {fit.parameters['beta_eff'] / fit.parameters['gamma']:.4f}")
        lines.append(f"  RMSE (cases) = {fit.rmse:.4f}")
        lines.append(f"  SSE (normalised) = {fit.sse:.6f}")
        lines.append("")
    lines.append("=== All methods ===")
    for name, results in fits.items():
        for fit in results:
            params = ", ".join(f"{k}={v:.6f}(se {fit.standardErrors[k]:.6f})" for k, v in fit.parameters.items())
            lines.append(f"{name} | {fit.method} | {params} | RMSE={fit.rmse:.4f} | SSE={fit.sse:.6f}")
    return _write_lines(path, lines)


def write_sensitivity_csv(path, rows: Sequence) -> str:
    """Sensitivity results as CSV."""
    frame = pd.DataFrame([
        {
            "parameter_name": r.parameterName,
            "perturbation_ratio": r.perturbationRatio,
            "output_metric": r.outputMetric,
            "baseline_value": r.baselineValue,
            "perturbed_value": r.perturbedValue,
            "impact": r.impact,
        }
        for r in rows
    ])
    target = _prepare(path)
    frame.to_csv(target, index=False)
    return str(target)


def write_sensitivity_summary(path, rows: Sequence) -> str:
    """Ranking of parameters by absolute impact on the peak infectious count."""
    peak = [r for r in rows if r.outputMetric == "peak_infectious"]
    final = [r for r in rows if r.outputMetric == "final_size"]
    lines = ["Sensitivity analysis summary (SEIR model, +/-10% one-at-a-time perturbation)", ""]
    lines.append("Impact = relative output change / relative input change (elasticity).")
    lines.append("")
    lines.append("Ranking by |impact| on peak infectious count:")
    params = {}
    for r in peak:
        params.setdefault(r.parameterName, []).append(r.impact)
    ranking = sorted(params.items(), key=lambda kv: -abs(np.mean(kv[1])))
    for rank, (name, values) in enumerate(ranking, start=1):
        lines.append(f"  {rank}. {name}: mean impact = {np.mean(values):.4f}")
    lines.append("")
    lines.append("Impact on final epidemic size:")
    for r in final:
        lines.append(f"  {r.parameterName} (ratio {r.perturbationRatio:.2f}): impact = {r.impact:.4f}")
    most = ranking[0][0] if ranking else "n/a"
    lines.append("")
    lines.append(f"Most influential parameter on the peak: {most}.")
    return _write_lines(path, lines)


def write_model_comparison(path, errors: Sequence, comparison, fits: Mapping[str, object]) -> str:
    """MSE/MAE per model and the comparison conclusion."""
    lines = ["Model prediction error comparison (in-sample fit to processed Hubei data)", ""]
    lines.append(f"{'model':<8}{'MSE(I)':>16}{'MAE(I)':>16}{'MSE(R)':>16}{'MAE(R)':>16}")
    for e in errors:
        lines.append(f"{e.modelName:<8}{e.mse:>16.6e}{e.mae:>16.6e}{_fmt(e.mseRecovered):>16}{_fmt(e.maeRecovered):>16}")
    lines.append("")
    lines.append("Best fitted parameters per model:")
    for name, fit in fits.items():
        params = ", ".join(f"{k}={v:.6f}" for k, v in fit.parameters.items())
        lines.append(f"  {name}: {params}")
    lines.append("")
    lines.append(f"Best model: {comparison.bestModelName}")
    lines.append(f"Conclusion: {comparison.conclusion}")
    return _write_lines(path, lines)


def _fmt(value: float) -> str:
    return "n/a" if not math.isfinite(value) else f"{value:.6e}"


def write_latent_comparison(path, rows: Sequence) -> str:
    """Latent-period infectiousness comparison."""
    lines = ["Comparison of infectiousness during the incubation (latent) period", ""]
    lines.append(f"{'infectious_in_latency':<24}{'peak_infectious':>18}{'total_infected':>18}{'R0_basic':>12}")
    for r in rows:
        lines.append(
            f"{str(r.withInfectiousness):<24}{r.peakInfectious:>18.2f}{r.totalInfected:>18.2f}"
            f"{r.basicReproductionNumber:>12.3f}"
        )
    if len(rows) == 2:
        without, with_latent = rows[0], rows[1]
        lines.append("")
        lines.append(
            f"Peak infectious change: {with_latent.peakInfectious - without.peakInfectious:+.2f} "
            f"({_pct(with_latent.peakInfectious, without.peakInfectious)})"
        )
        lines.append(
            f"Total infected change: {with_latent.totalInfected - without.totalInfected:+.2f} "
            f"({_pct(with_latent.totalInfected, without.totalInfected)})"
        )
        lines.append("Conclusion: allowing infection during the latent period increases both the peak and the "
                     "final epidemic size, so asymptomatic/latent transmission must be controlled.")
    return _write_lines(path, lines)


def _pct(new: float, old: float) -> str:
    if abs(old) < 1e-12:
        return "n/a"
    return f"{(new - old) / old * 100:+.2f}%"


def write_seir_summary(path, result: Mapping[str, np.ndarray], model) -> str:
    """Summary of the SEIR simulation."""
    peak_day = int(np.argmax(result["I"]))
    lines = [
        "SEIR model summary",
        f"Population N = {model.N}",
        f"beta = {model.beta}, sigma = {model.sigma}, gamma = {model.gamma}, contact rate r = {model.contact_rate}",
        f"Infectious during latency: {model.infectious_during_latency}",
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        f"Peak infectious count = {result['I'][peak_day]:.2f} on day {peak_day}",
        f"Final susceptible = {result['S'][-1]:.2f}",
        f"Final recovered = {result['R'][-1]:.2f}",
        f"Simulation days = {model.simulation_days}",
    ]
    return _write_lines(path, lines)


def write_analysis_summary(path, sections: Mapping[str, Sequence[str]]) -> str:
    """Brief analysis report combining all sections."""
    lines = [
        "Analysis summary: Markov chain infectious disease models and Brownian motion optimisation",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
    ]
    for title, body in sections.items():
        lines.append(f"## {title}")
        lines.extend(f"  {entry}" for entry in body)
        lines.append("")
    return _write_lines(path, lines)
