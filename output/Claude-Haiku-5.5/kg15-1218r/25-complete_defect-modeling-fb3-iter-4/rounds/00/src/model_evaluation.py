"""Sensitivity analysis, prediction metrics, model comparison and reporting."""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from parameter_estimation import FitReport

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


def compute_prediction_metrics(observed, predicted) -> dict:
    """Return MSE and MAE between observed and predicted arrays."""
    observed = np.asarray(observed, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    if observed.shape != predicted.shape:
        raise ValueError("observed and predicted must have the same shape")
    if observed.size == 0:
        raise ValueError("empty arrays cannot be evaluated")
    error = observed - predicted
    return {"mse": float(np.mean(error ** 2)), "mae": float(np.mean(np.abs(error)))}


def _summarize(model: SEIRModel, result: dict) -> dict:
    """Peak infection, peak day and final epidemic size of one run."""
    infected = result["I"]
    idx = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[idx]),
        "peak_day": int(result["time"][idx]),
        "final_size_fraction": float((model.N - result["S"][-1]) / model.N),
    }


def run_sensitivity_analysis(seir_config: dict, perturbation: float, csv_path,
                             summary_path, parameters=SENSITIVITY_PARAMETERS) -> list:
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is perturbed by +/- ``perturbation`` (fraction). Results are
    written to a CSV file; a text summary is written to ``summary_path``.

    Returns:
        List of summary lines.
    """
    if not 0 < perturbation < 1:
        raise ValueError("perturbation must lie in (0, 1)")
    base_model = SEIRModel(seir_config)
    base = _summarize(base_model, base_model.run_simulation())
    rows = []
    for name in parameters:
        nominal = float(getattr(base_model, name))
        for factor in (1.0 - perturbation, 1.0 + perturbation):
            cfg = dict(seir_config)
            cfg[name] = nominal * factor
            model = SEIRModel(cfg)
            summary = _summarize(model, model.run_simulation())
            peak_change = 0.0
            if base["peak_infected"] > 0:
                peak_change = 100.0 * (summary["peak_infected"] - base["peak_infected"]) \
                    / base["peak_infected"]
            size_change = 0.0
            if base["final_size_fraction"] > 0:
                size_change = 100.0 * (summary["final_size_fraction"]
                                       - base["final_size_fraction"]) \
                    / base["final_size_fraction"]
            rows.append({
                "parameter": name,
                "perturbation_percent": round((factor - 1.0) * 100.0, 4),
                "parameter_value": nominal * factor,
                "peak_infected": summary["peak_infected"],
                "peak_day": summary["peak_day"],
                "final_size_fraction": summary["final_size_fraction"],
                "peak_change_percent": peak_change,
                "final_size_change_percent": size_change,
            })
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(rows)
    frame.to_csv(csv_path, index=False, float_format="%.6f")

    max_change = {}
    for name in parameters:
        subset = frame[frame["parameter"] == name]
        max_change[name] = float(subset["peak_change_percent"].abs().max())
    most_sensitive = max(max_change, key=max_change.get)
    lines = [
        f"Base peak infected: {base['peak_infected']:.2f} on day {base['peak_day']}",
        f"Base final size fraction: {base['final_size_fraction']:.4f}",
        f"Perturbation: +/-{perturbation * 100:.1f}%",
    ]
    lines += [f"{name}: max |peak change| = {max_change[name]:.3f}%" for name in parameters]
    lines.append(f"Most sensitive parameter (peak infected): {most_sensitive}")
    _write_lines(summary_path, "Sensitivity Analysis Summary", lines)
    return lines


def run_latent_period_comparison(seir_config: dict, epsilon: float, output_path) -> list:
    """Compare SEIR outcomes with and without infectiousness in the latent period.

    Returns:
        List of summary lines (also written to ``output_path``).
    """
    if epsilon < 0:
        raise ValueError("epsilon must be non-negative")
    scenarios = {
        "without_latent_infectiousness": 0.0,
        "with_latent_infectiousness": float(epsilon),
    }
    outcomes = {}
    for name, value in scenarios.items():
        cfg = dict(seir_config)
        cfg["latent_infectiousness"] = value
        model = SEIRModel(cfg)
        outcomes[name] = _summarize(model, model.run_simulation())
    lines = []
    for name, summary in outcomes.items():
        lines.append(f"{name}: peak infected={summary['peak_infected']:.2f}, "
                     f"peak day={summary['peak_day']}, "
                     f"final size fraction={summary['final_size_fraction']:.4f}")
    diff = (outcomes["with_latent_infectiousness"]["final_size_fraction"]
            - outcomes["without_latent_infectiousness"]["final_size_fraction"])
    lines.append(f"Final size difference (with - without): {diff:+.4f}")
    _write_lines(output_path, "Latent Period Infectiousness Comparison", lines)
    return lines


def compare_models(observed_I, reports: list, output_path):
    """Compare fitted models' predictions of infected counts.

    A naive persistence baseline (previous day's value) is included.

    Returns:
        Tuple (rows, conclusion_lines).
    """
    observed = np.asarray(observed_I, dtype=float)
    candidates = {report.model_name: report.predicted_I for report in reports}
    candidates["persistence_baseline"] = np.concatenate([[observed[0]], observed[:-1]])
    rows = []
    for name, predicted in candidates.items():
        metrics = compute_prediction_metrics(observed, predicted)
        rows.append({"model": name, **metrics})
    best = min(rows, key=lambda row: row["mse"])
    lines = ["Model\tMSE\tMAE"]
    lines += [f"{row['model']}\t{row['mse']:.4f}\t{row['mae']:.4f}" for row in rows]
    conclusion = [f"Best model by MSE: {best['model']} (MSE={best['mse']:.4f})"]
    _write_lines(output_path, "Model Comparison (predictions of infected counts)",
                 lines + [""] + conclusion)
    return rows, conclusion


def write_analysis_summary(path, sections) -> Path:
    """Write the analysis report; ``sections`` is a list of (title, lines)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    out = ["Analysis Summary", "=" * 60,
           f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}", ""]
    for title, body in sections:
        out.append(title)
        out.append("-" * len(title))
        out.extend(body)
        out.append("")
    path.write_text("\n".join(out), encoding="utf-8")
    logger.info("analysis summary written to %s", path)
    return path


def _write_lines(path, title: str, lines: list) -> Path:
    """Write a titled list of lines to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    content = [title, "=" * len(title), ""] + list(lines)
    path.write_text("\n".join(content) + "\n", encoding="utf-8")
    return path


def fit_summary_lines(reports: list) -> list:
    """Human-readable fit assessment lines for the analysis report."""
    lines = []
    for report in reports:
        status = "converged" if report.success else "did not report convergence"
        lines.append(f"{report.model_name}: RMSE={report.rmse:.4f} ({status})")
    return lines
