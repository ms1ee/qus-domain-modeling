"""Writing of text and CSV result files."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


def write_lines(path, lines) -> Path:
    """Write text lines to a UTF-8 file, creating directories as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def write_csv(df: pd.DataFrame, path) -> Path:
    """Write a DataFrame to CSV, creating directories as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, float_format="%.6g")
    return path


def write_parameter_estimation(fits: dict, population: float, path) -> Path:
    """Write fitted parameters, standard errors and error metrics."""
    lines = [
        "Parameter estimation results",
        f"Population N = {population:.0f}",
        "Targets: active infectious cases I (SI) and I and removed R "
        "(SIR, SEIR)",
        "",
    ]
    for name in ("SI", "SIR", "SEIR"):
        fit = fits.get(name)
        lines.append(f"Model: {name}")
        if fit is None:
            lines.append("  fit unavailable (see log)")
            lines.append("")
            continue
        for param in fit["param_names"]:
            lines.append(
                f"  {param} = {fit['params'][param]:.6g} "
                f"+/- {fit['std_errors'][param]:.3g} (standard error)")
        if not np.isnan(fit["R0"]):
            lines.append(f"  R0 = beta/gamma = {fit['R0']:.4f}")
        lines.append(f"  MSE = {fit['mse']:.6g}")
        lines.append(f"  RMSE = {fit['rmse']:.6g}")
        lines.append(f"  MAE = {fit['mae']:.6g}")
        lines.append(f"  R2 = {fit['r2']:.4f}")
        lines.append(f"  converged = {fit['success']}")
        lines.append("")
    return write_lines(path, lines)


def write_model_comparison(rows: list, path) -> Path:
    """Write the model prediction error comparison table."""
    lines = [
        "Model prediction error comparison",
        "Observed series: daily active infectious cases I (Hubei data)",
        "",
        f"{'model':<10}{'MSE':>16}{'RMSE':>14}{'MAE':>14}{'n':>6}",
    ]
    for row in rows:
        lines.append(f"{row['model']:<10}{row['mse']:>16.6g}"
                     f"{row['rmse']:>14.6g}{row['mae']:>14.6g}{row['n']:>6d}")
    if rows:
        lines.append("")
        lines.append(f"Best model by MSE: {rows[0]['model']}")
    return write_lines(path, lines)


def write_latent_comparison(results: dict, path) -> Path:
    """Write the comparison of latent-period infectiousness scenarios."""
    lines = [
        "Latent period infectiousness comparison (SEIR model)",
        "",
    ]
    for label, summary in results.items():
        lines.append(label)
        lines.append(f"  peak infectious = {summary['peak_infectious']:.4f}")
        lines.append(f"  peak day = {summary['peak_day']:.0f}")
        lines.append(f"  final size = {summary['final_size']:.4f}")
        lines.append(f"  final recovered = {summary['final_recovered']:.4f}")
        lines.append("")
    base = next(iter(results.values()), None)
    if base is not None and len(results) > 1:
        lines.append("Relative change of final size versus the first scenario:")
        for label, summary in list(results.items())[1:]:
            if base["final_size"] != 0:
                change = 100.0 * (summary["final_size"] - base["final_size"]) \
                    / base["final_size"]
                lines.append(f"  {label}: {change:+.2f}%")
    return write_lines(path, lines)


def write_seir_summary(result: dict, path) -> Path:
    """Write a short summary of the classic SEIR run."""
    infectious = np.asarray(result["I"])
    lines = [
        "SEIR model summary (PRD parameters)",
        f"Basic reproduction number R0 = beta/gamma = "
        f"{result['R0_basic']:.4f}",
        f"Peak infectious = {infectious.max():.4f} on day "
        f"{int(np.argmax(infectious))}",
        f"Final susceptible = {result['S'][-1]:.4f}",
        f"Final recovered = {result['R'][-1]:.4f}",
    ]
    return write_lines(path, lines)


def write_analysis_summary(sections: list, path) -> Path:
    """Write the analysis report.

    Args:
        sections: List of (title, lines) tuples.
        path: Output file.
    """
    lines = ["Analysis summary", "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body if body else ["(no data)"])
        lines.append("")
    return write_lines(path, lines)
