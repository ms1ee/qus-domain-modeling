"""Analysis summary report generation."""

import datetime

import numpy as np

from config import write_lines


def fit_assessment_lines(label, observed, predicted):
    """Describe how well a model trajectory matches the observed series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)[:obs.size]
    rmse = float(np.sqrt(np.mean((pred - obs) ** 2)))
    span = float(obs.max() - obs.min())
    nrmse = rmse / span if span > 0 else float("nan")
    if not np.isfinite(nrmse):
        assessment = "not assessable (constant observations)"
    elif nrmse < 0.2:
        assessment = "good fit"
    elif nrmse < 0.5:
        assessment = "moderate fit"
    else:
        assessment = "poor fit"
    return [
        f"{label}: RMSE = {rmse:.1f}, normalized RMSE = {nrmse:.3f} -> {assessment}",
        f"  observed peak = {obs.max():.0f} on day {int(np.argmax(obs))}; "
        f"predicted peak = {pred.max():.0f} on day {int(np.argmax(pred))}",
    ]


def write_analysis_summary(path, sections):
    """Write the analysis summary.

    Parameters
    ----------
    sections : list of (str, list of str)
        Section title and body lines, written in order.
    """
    lines = [
        "Analysis summary",
        "=" * 60,
        f"Generated: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
    ]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    write_lines(path, lines)
    return path
