"""Model prediction error metrics, parameter sensitivity analysis, comparison of
models and the latent-period infectiousness study."""

import os

import numpy as np
import pandas as pd

from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel


def _pair(y_true, y_pred):
    """Validate and return two equal-length, non-empty float arrays."""
    true = np.asarray(y_true, dtype=float)
    pred = np.asarray(y_pred, dtype=float)
    if true.size == 0 or true.shape != pred.shape:
        raise ValueError("y_true and y_pred must be non-empty arrays of equal shape")
    if not (np.all(np.isfinite(true)) and np.all(np.isfinite(pred))):
        raise ValueError("y_true and y_pred must contain only finite values")
    return true, pred


def mse(y_true, y_pred):
    """Mean squared error."""
    true, pred = _pair(y_true, y_pred)
    return float(np.mean((true - pred) ** 2))


def mae(y_true, y_pred):
    """Mean absolute error."""
    true, pred = _pair(y_true, y_pred)
    return float(np.mean(np.abs(true - pred)))


def compare_model_predictions(observed_I, observed_R, predictions):
    """Compare predictions of several models against observed I and R.

    Parameters
    ----------
    predictions : dict
        Mapping model name -> dict with keys "I" and "R" (arrays).

    Returns
    -------
    list[dict]
        One row per model with MSE and MAE for I and R, sorted by mean MSE.
    """
    rows = []
    obs_i = np.asarray(observed_I, dtype=float)
    obs_r = np.asarray(observed_R, dtype=float)
    for name, pred in predictions.items():
        pred_i = np.asarray(pred["I"], dtype=float)[: obs_i.size]
        pred_r = np.asarray(pred["R"], dtype=float)[: obs_r.size]
        row = {
            "model": name,
            "MSE_I": mse(obs_i, pred_i),
            "MAE_I": mae(obs_i, pred_i),
            "MSE_R": mse(obs_r, pred_r),
            "MAE_R": mae(obs_r, pred_r),
        }
        row["MSE_mean"] = (row["MSE_I"] + row["MSE_R"]) / 2.0
        row["MAE_mean"] = (row["MAE_I"] + row["MAE_R"]) / 2.0
        rows.append(row)
    rows.sort(key=lambda item: item["MSE_mean"])
    return rows


def write_model_comparison(rows, path):
    """Write the model comparison table and the best-model conclusion."""
    lines = ["Model comparison: prediction accuracy on Hubei COVID-19 data", "=" * 64, ""]
    header = f"{'model':<10}{'MSE_I':>14}{'MAE_I':>14}{'MSE_R':>14}{'MAE_R':>14}{'MSE_mean':>14}"
    lines.append(header)
    for row in rows:
        lines.append(
            f"{row['model']:<10}{row['MSE_I']:>14.4f}{row['MAE_I']:>14.4f}"
            f"{row['MSE_R']:>14.4f}{row['MAE_R']:>14.4f}{row['MSE_mean']:>14.4f}"
        )
    lines.append("")
    if rows:
        best = rows[0]
        lines.append(
            f"Conclusion: {best['model']} gives the smallest average MSE "
            f"({best['MSE_mean']:.4f}) and is the preferred model for this dataset."
        )
    return _write_lines(lines, path)


def _seir_base_config(base_config=None):
    """Merge a user configuration into the SEIR defaults."""
    cfg = dict(SEIR_DEFAULTS)
    if base_config:
        cfg.update(base_config)
    return cfg


def _seir_metrics(config):
    """Run SEIR and return summary metrics."""
    model = SEIRModel(config)
    result = model.run_simulation()
    infected = result["I"]
    peak_index = int(np.argmax(infected))
    return {
        "R0": result["R0_basic"],
        "peak_infected": float(infected[peak_index]),
        "peak_day": peak_index,
        "final_size": float(1.0 - result["S"][-1] / model.N),
        "total_infected": float(model.N - result["S"][-1]),
    }


def sensitivity_analysis(base_config=None, factors=(0.8, 0.9, 1.1, 1.2),
                         parameters=("beta", "sigma", "gamma", "r")):
    """Vary one SEIR parameter at a time and record the effect on key outputs.

    Returns
    -------
    list[dict]
        One row per (parameter, factor) with R0, peak infected, peak day,
        final size and the relative change of the peak versus the baseline.
    """
    base = _seir_base_config(base_config)
    base_metrics = _seir_metrics(base)
    base_peak = base_metrics["peak_infected"]
    rows = []
    for name in parameters:
        for factor in factors:
            cfg = dict(base)
            cfg[name] = base[name] * factor
            metrics = _seir_metrics(cfg)
            change = 0.0
            if base_peak > 0:
                change = 100.0 * (metrics["peak_infected"] - base_peak) / base_peak
            rows.append({
                "parameter": name,
                "factor": factor,
                "value": cfg[name],
                "R0": metrics["R0"],
                "peak_infected": metrics["peak_infected"],
                "peak_day": metrics["peak_day"],
                "final_size": metrics["final_size"],
                "peak_change_pct": change,
            })
    return rows


def summarize_sensitivity(rows):
    """Rank parameters by the largest absolute change of the epidemic peak."""
    impact = {}
    for row in rows:
        impact[row["parameter"]] = max(impact.get(row["parameter"], 0.0), abs(row["peak_change_pct"]))
    ranking = sorted(impact.items(), key=lambda item: item[1], reverse=True)
    lines = ["Sensitivity analysis summary (SEIR model)", "=" * 48, ""]
    lines.append("Parameters ranked by maximum absolute change of the peak infected count:")
    for rank, (name, value) in enumerate(ranking, start=1):
        lines.append(f"  {rank}. {name}: max |change| = {value:.2f}%")
    if ranking:
        lines.append("")
        lines.append(
            f"Most influential parameter: {ranking[0][0]}. The epidemic size and peak are most "
            "sensitive to changes in this parameter."
        )
    return lines


def latent_period_comparison(base_config=None):
    """Compare SEIR models with and without infectiousness during the latent period.

    Returns
    -------
    dict
        ``"rows"``: metrics per scenario; ``"difference"``: infectious minus
        non-infectious latent period.
    """
    base = _seir_base_config(base_config)
    scenarios = [
        ("latent period non-infectious", 0.0),
        ("latent period infectious", 1.0),
    ]
    rows = []
    for label, factor in scenarios:
        cfg = dict(base, latent_infectious_factor=factor)
        rows.append({"scenario": label, "latent_infectious_factor": factor, **_seir_metrics(cfg)})
    difference = {
        key: rows[1][key] - rows[0][key]
        for key in ("peak_infected", "peak_day", "final_size", "total_infected")
    }
    return {"rows": rows, "difference": difference}


def write_latent_comparison(result, path):
    """Write the latent-period comparison to a text file."""
    lines = ["Latent period infectiousness comparison (SEIR)", "=" * 56, ""]
    for row in result["rows"]:
        lines.append(f"Scenario: {row['scenario']} (factor={row['latent_infectious_factor']})")
        lines.append(f"  R0 (beta*r/gamma)  = {row['R0']:.4f}")
        lines.append(f"  peak infected      = {row['peak_infected']:.2f} on day {row['peak_day']}")
        lines.append(f"  final size         = {row['final_size']:.4f}")
        lines.append(f"  total infected     = {row['total_infected']:.2f}")
        lines.append("")
    diff = result["difference"]
    lines.append("Difference (infectious latent - non-infectious latent):")
    lines.append(f"  peak infected      = {diff['peak_infected']:+.2f}")
    lines.append(f"  peak day           = {diff['peak_day']:+.0f}")
    lines.append(f"  final size         = {diff['final_size']:+.4f}")
    lines.append(f"  total infected     = {diff['total_infected']:+.2f}")
    return _write_lines(lines, path)


def write_csv(rows, path):
    """Write a list of dict rows to a CSV file."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def write_lines(lines, path):
    """Write text lines to a file, creating directories if needed."""
    return _write_lines(lines, path)


def _write_lines(lines, path):
    """Internal helper writing UTF-8 text."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
