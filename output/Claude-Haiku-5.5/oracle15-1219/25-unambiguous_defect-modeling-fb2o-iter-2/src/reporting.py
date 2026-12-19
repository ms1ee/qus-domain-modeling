"""Analysis summary report generation (output/reports/analysis_summary.txt)."""

import math

import numpy as np

from config import write_text_lines


def _fmt(value, digits=4):
    """Format a float for the report; NaN is shown as 'n/a'."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "n/a"
    return f"{value:.{digits}f}"


def _fit_assessment(fits):
    lines = []
    for name, fit in fits.items():
        lines.append(f"{name}: train MAE = {_fmt(fit.train_errors.mae)}, "
                     f"test MAE = {_fmt(fit.test_errors.mae)}, "
                     f"optimizer success = {fit.success}")
    return lines or ["No model was fitted."]


def _estimate_lines(fits):
    lines = []
    for name, fit in fits.items():
        values = "; ".join(f"{e.parameter_name} = {_fmt(e.fitted_value, 6)} "
                           f"(+/- {_fmt(e.error, 6)})" for e in fit.estimates)
        lines.append(f"{name}: {values}")
    return lines or ["No parameter estimates available."]


def _prediction_lines(fits):
    lines = []
    for name, fit in fits.items():
        lines.append(f"{name}: MSE (train) = {_fmt(fit.train_errors.mse, 2)}, "
                     f"MAE (train) = {_fmt(fit.train_errors.mae, 2)}, "
                     f"MSE (test) = {_fmt(fit.test_errors.mse, 2)}, "
                     f"MAE (test) = {_fmt(fit.test_errors.mae, 2)}")
    return lines or ["No prediction errors available."]


def _sensitivity_lines(indices):
    lines = []
    for name, idx in indices.items():
        lines.append(f"{name}: S(final size) = {_fmt(idx['final_size'])}, "
                     f"S(peak infected) = {_fmt(idx['peak_infected'])}")
    return lines or ["Sensitivity analysis not available."]


def _conclusions(fits, latent, isolation, spatial):
    lines = []
    usable = [f for f in fits.values() if np.isfinite(f.test_errors.mae)]
    if usable:
        best = min(usable, key=lambda f: f.test_errors.mae)
        lines.append(f"Best hold-out accuracy: {best.model_name} (MAE = {_fmt(best.test_errors.mae, 2)}).")
    if latent:
        lines.append("Infectiousness during the incubation period changes the SEIR peak by "
                     f"{_fmt(latent['peak_infected_difference'], 2)} individuals.")
    if isolation:
        lines.append(f"Isolation (before/after) reduces the peak infectious count of the "
                     f"isolation SEIR model from {_fmt(isolation['peak_before'], 1)} to "
                     f"{_fmt(isolation['peak_after'], 1)}.")
    if spatial:
        none = spatial.get("none")
        combined = spatial.get("combined")
        if none and combined:
            lines.append(f"Spatial model: combined isolation changes the peak infectious count from "
                         f"{_fmt(none['peak_infected'], 1)} to {_fmt(combined['peak_infected'], 1)}.")
    return lines or ["No conclusions could be drawn (some analyses failed)."]


def _validation_lines(results):
    if not results:
        return ["No validation results."]
    return [f"[{'PASS' if r.passed else 'FAIL'}] {r.check_type}: {r.message}" for r in results]


def build_report(path, context):
    """Write the analysis summary.

    ``context`` keys (all optional): fits (dict of FitResult), indices (sensitivity),
    latent (latent-period comparison dict), isolation (dict with peak_before/peak_after),
    spatial (dict strategy -> summary), validation (list of ValidationResult),
    r0_info (dict).
    """
    fits = context.get("fits", {})
    sections = [
        ("1. Model fit assessment", _fit_assessment(fits)),
        ("2. Parameter estimation results", _estimate_lines(fits)),
        ("3. Prediction accuracy analysis", _prediction_lines(fits)),
        ("4. Sensitivity analysis results", _sensitivity_lines(context.get("indices", {}))),
        ("5. Model comparison conclusions", _conclusions(
            fits, context.get("latent"), context.get("isolation"), context.get("spatial"))),
        ("6. Data and settings validation", _validation_lines(context.get("validation", []))),
    ]
    r0 = context.get("r0_info", {})
    if r0:
        sections.insert(0, ("0. Basic reproduction numbers",
                            [f"{k} = {_fmt(v)}" for k, v in r0.items()]))
    lines = ["Analysis summary: infectious disease models and Brownian motion", "=" * 66, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    return write_text_lines(path, lines)
