"""Writers for text, CSV and JSON deliverables."""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path


def _prepare(path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def write_text_lines(path, lines) -> Path:
    """Write a list of strings as a UTF-8 text file."""
    path = _prepare(path)
    path.write_text("\n".join(str(line) for line in lines) + "\n", encoding="utf-8")
    return path


def write_json(obj, path) -> Path:
    """Write a JSON configuration or result file."""
    path = _prepare(path)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(obj, handle, indent=2, ensure_ascii=False)
    return path


def write_csv(path, rows, columns) -> Path:
    """Write dictionaries to a CSV file with the given column order."""
    path = _prepare(path)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return path


def _fmt(value) -> str:
    if isinstance(value, float):
        if math.isnan(value):
            return "nan"
        return f"{value:.6g}"
    return str(value)


def write_table(path, title, rows, columns) -> Path:
    """Write a fixed-width text table."""
    lines = [title, "=" * len(title), ""]
    widths = {c: max(len(c), *(len(_fmt(r.get(c, ""))) for r in rows)) if rows else len(c)
              for c in columns}
    lines.append("  ".join(f"{c:<{widths[c]}}" for c in columns))
    for row in rows:
        lines.append("  ".join(f"{_fmt(row.get(c, '')):<{widths[c]}}" for c in columns))
    return write_text_lines(path, lines)


def write_parameter_estimation(path, fits: dict, method: str) -> Path:
    """Write fitted parameters, standard errors and derived R0 values."""
    lines = [
        "Parameter estimation results (fitted to Hubei COVID-19 daily series)",
        f"Optimisation method: {method}",
        "",
    ]
    for name, fit in fits.items():
        lines.append(f"Model: {name}")
        lines.append(f"  fit success: {fit.success}")
        lines.append(f"  RMSE of infectious series: {fit.rmse:.4f}")
        lines.append(f"  {'parameter':<12}{'fitted value':>16}{'std error':>16}{'rel. error (%)':>18}")
        values = {}
        for est in fit.estimates:
            rel = abs(est.error / est.fitted_value) * 100 if est.fitted_value else float("nan")
            lines.append(
                f"  {est.parameter_name:<12}{est.fitted_value:>16.6g}"
                f"{est.error:>16.6g}{rel:>18.4g}"
            )
            values[est.parameter_name] = est.fitted_value
        beta_key = "beta_eff" if "beta_eff" in values else "beta"
        if beta_key in values and "gamma" in values and values["gamma"] > 0:
            lines.append(f"  derived R0 = {beta_key}/gamma = {values[beta_key] / values['gamma']:.4f}")
        lines.append("")
    return write_text_lines(path, lines)


def write_model_comparison(path, rows) -> Path:
    """Write MSE/MAE comparison of model predictions against observed data."""
    return write_table(
        path,
        "Model prediction error comparison (infectious cases)",
        rows,
        ["model", "mse", "mae", "n_points"],
    )


def write_latent_comparison(path, rows) -> Path:
    """Write the comparison of models with and without incubation-period infectiousness."""
    return write_table(
        path,
        "Latent-period infectiousness comparison (SEIR)",
        rows,
        ["latent_infectivity", "peak_infectious", "peak_day", "final_size",
         "R0_basic", "final_size_change_pct"],
    )


def write_analysis_summary(path, sections) -> Path:
    """Write the brief analysis report. ``sections`` is a list of (title, lines)."""
    lines = ["Analysis summary", "===============", ""]
    for index, (title, body) in enumerate(sections, start=1):
        lines.append(f"{index}. {title}")
        lines.extend(f"   {line}" for line in body)
        lines.append("")
    return write_text_lines(path, lines)


def write_matching_log(path, lines) -> Path:
    """Write the column-matching log produced by the data processor."""
    return write_text_lines(path, ["Column matching log", ""] + list(lines))
