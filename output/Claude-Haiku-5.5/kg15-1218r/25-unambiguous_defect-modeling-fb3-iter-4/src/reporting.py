"""Text and CSV writers for the result files and the analysis summary."""

from __future__ import annotations

import datetime as dt
import logging
from pathlib import Path
from typing import Mapping, Sequence, Union

import numpy as np
import pandas as pd

from model_evaluation import LatentPeriodComparison, ModelEvaluation
from parameter_estimation import EstimationResult

logger = logging.getLogger(__name__)

PathLike = Union[str, Path]


def write_text(path: PathLike, lines: Sequence[str]) -> str:
    """Write lines to a UTF-8 text file, creating parent folders."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("Wrote %s", target)
    return str(target)


def write_parameter_estimation(results: Sequence[EstimationResult], path: PathLike,
                               population: float, configured_method: str) -> str:
    """parameter_estimation.txt: fitted values and errors for every model and method."""
    lines = [
        "Parameter estimation results",
        f"Generated: {dt.datetime.now().isoformat(timespec='seconds')}",
        f"Population N = {population:.0f}",
        f"Configured method: {configured_method}",
        "Estimation error = RMSE of fitted I and R curves against observations",
        "",
    ]
    for result in results:
        lines.append(f"Model: {result.model} | method: {result.method} | "
                     f"converged: {result.success}")
        for key, value in result.parameters.items():
            lines.append(f"  {key} = {value:.6f}")
        lines.append(f"  estimation error (RMSE) = {result.rmse:.4f}")
        lines.append(f"  sum of squared errors = {result.sse:.4f}")
        lines.append("")
    return write_text(path, lines)


def write_seir_summary(result: Mapping, model, path: PathLike) -> str:
    """seir_summary.txt: key quantities of the SEIR run."""
    infectious = np.asarray(result["I"])
    peak_day = int(np.argmax(infectious))
    lines = [
        "SEIR model summary",
        f"Total population N = {model.N:.0f}",
        f"beta = {model.beta}",
        f"contact rate r = {model.r}",
        f"sigma = {model.sigma}",
        f"gamma = {model.gamma}",
        f"latent infectiousness = {model.latent_infectiousness}",
        f"Basic reproduction number R0 = beta*r/gamma = {result['R0_basic']:.4f}",
        f"Simulation days = {model.duration_days}",
        f"Peak infectious count = {infectious.max():.2f} on day {peak_day}",
        f"Final removed count = {result['R'][-1]:.2f}",
        f"Final susceptible count = {result['S'][-1]:.2f}",
    ]
    return write_text(path, lines)


def write_sensitivity_csv(rows: Sequence[Mapping], path: PathLike) -> str:
    """sensitivity_analysis.csv: one row per perturbed parameter setting."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(list(rows)).to_csv(target, index=False, float_format="%.6f")
    logger.info("Wrote %s", target)
    return str(target)


def write_sensitivity_summary(rows: Sequence[Mapping], ratio: float, path: PathLike) -> str:
    """sensitivity_analysis_summary.txt: parameters ranked by sensitivity."""
    lines = [
        "Sensitivity analysis summary (SEIR model)",
        f"Perturbation ratio = +/-{ratio}",
        "Sensitivity index = (relative output change) / (relative parameter change)",
        "",
    ]
    ranking = {}
    for row in rows:
        if row["parameter"] == "baseline":
            lines.append(f"Baseline: peak infectious = {row['peak_infectious']:.2f}, "
                         f"final size = {row['final_size']:.2f}")
            continue
        ranking.setdefault(row["parameter"], []).append(row["peak_sensitivity_index"])
        lines.append(
            f"{row['parameter']:>6} ratio {row['perturbation_ratio']:+.2f}: "
            f"value = {row['parameter_value']:.5f}, peak = {row['peak_infectious']:.2f}, "
            f"final = {row['final_size']:.2f}, "
            f"peak index = {row['peak_sensitivity_index']:+.3f}, "
            f"final index = {row['final_size_sensitivity_index']:+.3f}")
    lines.append("")
    lines.append("Parameters ranked by mean |peak sensitivity index|:")
    ordered = sorted(ranking.items(), key=lambda kv: -np.mean(np.abs(kv[1])))
    for name, values in ordered:
        lines.append(f"  {name}: {float(np.mean(np.abs(values))):.4f}")
    return write_text(path, lines)


def write_model_comparison(evaluation: ModelEvaluation, path: PathLike) -> str:
    """model_comparison.txt: MSE and MAE of each model."""
    lines = [
        "Model prediction error comparison",
        f"Evaluation date: {evaluation.evaluation_date.isoformat()}",
        "",
        f"{'model':<8}{'channel':<10}{'MSE':>18}{'MAE':>18}",
    ]
    for row in evaluation.rows:
        lines.append(f"{row['model']:<8}{row['channel']:<10}"
                     f"{row['mse']:>18.4f}{row['mae']:>18.4f}")
    lines.append("")
    lines.append(f"Best model (lowest mean MSE): {evaluation.best_model_name}")
    return write_text(path, lines)


def write_latent_comparison(comparison: LatentPeriodComparison, path: PathLike) -> str:
    """latent_period_comparison.txt: effect of infectiousness during incubation."""
    without = comparison.details["without_latent"]
    with_latent = comparison.details["with_latent"]
    lines = [
        "Latent period (incubation) infectiousness comparison",
        f"Latent infectiousness factor (with latent transmission) = "
        f"{comparison.details['latent_factor']}",
        "",
        f"Without infectiousness in latent period: peak I = {without['peak_infectious']:.2f} "
        f"(day {without['peak_day']}), final size = {without['final_size']:.2f}",
        f"With infectiousness in latent period:    peak I = {with_latent['peak_infectious']:.2f} "
        f"(day {with_latent['peak_day']}), final size = {with_latent['final_size']:.2f}",
        "",
        f"Infectious during latent period: {comparison.infectious_during_latent_period}",
        f"Outcome difference (final size, with - without) = {comparison.outcome_difference:.2f}",
    ]
    return write_text(path, lines)


def write_analysis_summary(path: PathLike, sections: Sequence[tuple]) -> str:
    """analysis_summary.txt: a titled list of text sections.

    ``sections`` is a sequence of (title, lines) pairs.
    """
    lines = ["Analysis summary: Markov chain infectious disease models",
             f"Generated: {dt.datetime.now().isoformat(timespec='seconds')}", ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    return write_text(path, lines)
