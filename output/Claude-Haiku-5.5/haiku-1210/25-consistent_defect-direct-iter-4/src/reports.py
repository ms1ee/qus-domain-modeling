"""Writers for all text and CSV result files described in the PRD."""

import csv
import math
from pathlib import Path


def _ensure_parent(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)


def write_text(path, text):
    """Write a text file (UTF-8), creating parent folders."""
    _ensure_parent(path)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text if text.endswith("\n") else text + "\n")
    return Path(path)


def _fmt(value, spec=".6g"):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "nan"
    if isinstance(value, float) and math.isinf(value):
        return "inf"
    return format(value, spec)


def format_parameter_estimation(fits, data_info=""):
    """Create the text body of results/parameter_estimation.txt."""
    lines = ["PARAMETER ESTIMATION RESULTS", "=" * 40]
    if data_info:
        lines.append(data_info)
    for name, fit in fits.items():
        lines.append("")
        lines.append(f"Model: {name}")
        lines.append(f"  converged: {fit['success']} ({fit['message']})")
        lines.append(f"  fit window: first {fit['n_fit']} observations")
        for param, value in fit["params"].items():
            se = fit["std_errors"].get(param, math.nan)
            lines.append(f"  {param} = {_fmt(value)} +/- {_fmt(se, '.3g')} (standard error)")
        lines.append(f"  RMSE (fit window) = {_fmt(fit['rmse'], '.4f')}")
        if name == "SI":
            lines.append("  basic reproduction number: not defined (no recovery)")
        else:
            lines.append(f"  basic reproduction number R0 = {_fmt(fit['r0'], '.4f')}")
    return "\n".join(lines)


def write_parameter_estimation(path, fits, data_info=""):
    return write_text(path, format_parameter_estimation(fits, data_info))


def write_model_comparison(path, rows, conclusion):
    """Write results/model_comparison.txt with MSE and MAE per model."""
    lines = ["MODEL COMPARISON: PREDICTION ERRORS (infected series I)", "=" * 60]
    header = f"{'model':<8}{'fit_MSE':>16}{'fit_MAE':>14}{'test_MSE':>16}{'test_MAE':>14}"
    lines.append(header)
    for row in rows:
        lines.append(f"{row['model']:<8}{_fmt(row['fit_MSE'], '.4f'):>16}"
                     f"{_fmt(row['fit_MAE'], '.4f'):>14}"
                     f"{_fmt(row['test_MSE'], '.4f'):>16}"
                     f"{_fmt(row['test_MAE'], '.4f'):>14}")
    lines.append("")
    lines.append("fit = in-sample errors on the fit window; test = out-of-sample errors")
    lines.append("on the final observations after fitting only the fit window.")
    lines.append("")
    lines.append("Conclusion: " + conclusion)
    return write_text(path, "\n".join(lines))


def write_sensitivity_csv(path, rows):
    """Write results/sensitivity_analysis.csv."""
    _ensure_parent(path)
    if not rows:
        raise ValueError("no sensitivity rows to write")
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return Path(path)


def write_sensitivity_summary(path, lines):
    """Write results/sensitivity_analysis_summary.txt."""
    return write_text(path, "\n".join(["SENSITIVITY ANALYSIS SUMMARY", "=" * 40] + list(lines)))


def write_latent_comparison(path, comparison):
    """Write results/latent_period_comparison.txt."""
    lines = ["INFECTIOUSNESS DURING THE INCUBATION (LATENT) PERIOD", "=" * 60]
    lines.append(f"relative infectiousness of exposed individuals: epsilon = {comparison['epsilon']}")
    lines.append("")
    lines.append(f"{'scenario':<28}{'peak_I':>12}{'peak_day':>10}{'attack_rate':>14}{'R0':>10}")
    for key, label in (("standard", "exposed not infectious"), ("latent", "exposed infectious")):
        item = comparison[key]
        lines.append(f"{label:<28}{_fmt(item['peak_I'], '.2f'):>12}{item['peak_day']:>10d}"
                     f"{_fmt(item['attack_rate'], '.4f'):>14}{_fmt(item['R0'], '.4f'):>10}")
    lines.append("")
    lines.append(f"difference in peak infected (latent - standard) = "
                 f"{_fmt(comparison['delta_peak'], '.2f')}")
    lines.append(f"difference in attack rate (latent - standard) = "
                 f"{_fmt(comparison['delta_attack_rate'], '.4f')}")
    return write_text(path, "\n".join(lines))


def write_spatial_strategies(path, rows):
    """Write results/spatial_isolation_strategies.txt."""
    lines = ["SPATIAL ISOLATION STRATEGY COMPARISON", "=" * 60]
    lines.append(f"{'strategy':<28}{'ever_infected':>15}{'peak_I':>10}{'peak_day':>10}{'final_R':>10}")
    for row in rows:
        lines.append(f"{row['strategy']:<28}{row['ever_infected']:>15.0f}{row['peak_I']:>10.0f}"
                     f"{row['peak_day']:>10.1f}{row['final_R']:>10.0f}")
    return write_text(path, "\n".join(lines))


def write_seir_summary(path, lines):
    """Write data/seir_summary.txt."""
    return write_text(path, "\n".join(["SEIR MODEL SUMMARY", "=" * 30] + list(lines)))


def write_analysis_summary(path, sections):
    """Write reports/analysis_summary.txt from a list of (title, body) tuples."""
    lines = ["ANALYSIS SUMMARY", "=" * 60]
    for title, body in sections:
        lines.append("")
        lines.append(title.upper())
        lines.append("-" * len(title))
        lines.append(body)
    return write_text(path, "\n".join(lines))
