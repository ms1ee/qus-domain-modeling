"""Prediction accuracy, parameter sensitivity and latent-period comparison."""

import logging
import math
from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from parameter_estimation import MODEL_NAMES, fit_model

logger = logging.getLogger(__name__)

SENSITIVE_PARAMETERS = ("beta", "sigma", "gamma", "r")
SENSITIVITY_METRICS = ("final_size_fraction", "peak_infected", "R0_basic")


def error_metrics(observed, predicted):
    """Return (MSE, MAE) between observed and predicted arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.size == 0:
        return float("nan"), float("nan")
    err = pred - obs
    return float(np.mean(err ** 2)), float(np.mean(np.abs(err)))


def compare_models(data, population, train_fraction=0.8):
    """Compare SI, SIR and SEIR on in-sample and holdout (forecast) errors.

    Each model is fitted to the first ``train_fraction`` of the data and its
    forecast from the first observation is evaluated on the remaining days.
    Returns (rows, n_train).
    """
    if not 0.0 < train_fraction < 1.0:
        raise ValueError("train_fraction must lie strictly between 0 and 1")
    total = len(data)
    n_train = max(5, min(total - 1, int(round(train_fraction * total))))
    rows = []
    for name in MODEL_NAMES:
        try:
            fit = fit_model(name, data, population, n_train=n_train)
        except (RuntimeError, ValueError, np.linalg.LinAlgError) as exc:
            logger.error("model comparison: %s failed: %s", name, exc)
            rows.append({"model": name, "status": f"failed: {exc}"})
            continue
        predicted = fit["prediction"][:, fit["I_index"]]
        observed = fit["observed_I"]
        mse_in, mae_in = error_metrics(observed[:n_train], predicted[:n_train])
        mse_out, mae_out = error_metrics(observed[n_train:], predicted[n_train:])
        rows.append({
            "model": name,
            "status": "ok",
            "in_sample_MSE": mse_in,
            "in_sample_MAE": mae_in,
            "holdout_MSE": mse_out,
            "holdout_MAE": mae_out,
            "R0": fit["R0"],
            "parameters": fit["parameters"],
        })
    return rows, n_train


def format_comparison(rows, n_train, total):
    """Return text lines for the model comparison table."""
    lines = [
        f"Model comparison on observed infectious counts (train = first {n_train} of {total} days)",
        "MSE and MAE are computed on the infectious count I(t).",
        "",
        f"{'model':<8}{'in-MSE':>16}{'in-MAE':>14}{'holdout-MSE':>18}{'holdout-MAE':>16}",
    ]
    for row in rows:
        if row.get("status") != "ok":
            lines.append(f"{row['model']:<8}{row.get('status', 'failed')}")
            continue
        lines.append(
            f"{row['model']:<8}{row['in_sample_MSE']:>16.2f}{row['in_sample_MAE']:>14.2f}"
            f"{row['holdout_MSE']:>18.2f}{row['holdout_MAE']:>16.2f}"
        )
    ok_rows = [r for r in rows if r.get("status") == "ok" and np.isfinite(r["holdout_MSE"])]
    if ok_rows:
        best = min(ok_rows, key=lambda r: r["holdout_MSE"])
        lines.append("")
        lines.append(f"Best forecast (lowest holdout MSE): {best['model']}")
    return lines


def write_model_comparison(rows, n_train, total, path):
    """Write the model comparison text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = format_comparison(rows, n_train, total)
    path.write_text("\n".join(text) + "\n", encoding="utf-8")
    return path


def run_seir_metrics(config):
    """Run an SEIR configuration and return summary metrics."""
    model = SEIRModel(config)
    result = model.run_simulation()
    infectious = result["I"]
    peak_index = int(np.argmax(infectious))
    return {
        "peak_infected": float(infectious[peak_index]),
        "peak_day": peak_index,
        "final_size_fraction": float(result["R"][-1] / model.N),
        "R0_basic": float(result["R0_basic"]),
    }


def sensitivity_analysis(base_config, factors=(0.5, 0.8, 1.0, 1.2, 1.5),
                         parameters=SENSITIVE_PARAMETERS):
    """Scale each parameter by the given factors and record SEIR outcomes.

    Returns (table, elasticities, baseline): a DataFrame with one row per
    parameter and factor, elasticities of each metric with respect to each
    parameter (computed from the smallest and largest factors), and the
    baseline metrics.
    """
    base = dict(base_config)
    baseline = run_seir_metrics(base)
    rows = []
    for parameter in parameters:
        if parameter not in base:
            logger.warning("sensitivity: parameter %s not in configuration", parameter)
            continue
        for factor in factors:
            cfg = dict(base)
            cfg[parameter] = float(base[parameter]) * float(factor)
            try:
                metrics = run_seir_metrics(cfg)
            except ValueError as exc:
                logger.warning("sensitivity run %s x%.2f rejected: %s", parameter, factor, exc)
                metrics = {key: float("nan") for key in ("peak_infected", "peak_day",
                                                         "final_size_fraction", "R0_basic")}
            rows.append({"parameter": parameter, "factor": factor, "value": cfg[parameter], **metrics})
    table = pd.DataFrame(rows)
    elasticities = compute_elasticities(table, baseline, parameters)
    return table, elasticities, baseline


def compute_elasticities(table, baseline, parameters=SENSITIVE_PARAMETERS):
    """Elasticity (relative output change / relative input change) per parameter."""
    result = {}
    if table.empty:
        return result
    low, high = float(table["factor"].min()), float(table["factor"].max())
    if high == low:
        return result
    for parameter in parameters:
        sub = table[table["parameter"] == parameter].set_index("factor")
        if low not in sub.index or high not in sub.index:
            continue
        entry = {}
        for metric in SENSITIVITY_METRICS:
            base_value = baseline.get(metric, float("nan"))
            if not math.isfinite(base_value) or base_value == 0:
                entry[metric] = float("nan")
                continue
            delta = float(sub.loc[high, metric]) - float(sub.loc[low, metric])
            entry[metric] = (delta / base_value) / (high - low)
        result[parameter] = entry
    return result


def format_sensitivity(table, elasticities, baseline):
    """Return text lines summarising the sensitivity analysis."""
    lines = [
        "Sensitivity analysis of the SEIR model",
        "Each parameter is scaled by the factors listed in sensitivity_analysis.csv.",
        "",
        f"Baseline: peak infected = {baseline['peak_infected']:.2f} on day {baseline['peak_day']}, "
        f"final size = {baseline['final_size_fraction']:.4f}, R0 = {baseline['R0_basic']:.4f}",
        "",
        "Elasticities (relative change of output per relative change of input):",
    ]
    if not elasticities:
        lines.append("  not available")
    for parameter, entry in elasticities.items():
        lines.append(
            f"  {parameter:<6} final_size={entry['final_size_fraction']:+.4f}  "
            f"peak_infected={entry['peak_infected']:+.4f}  R0={entry['R0_basic']:+.4f}"
        )
    if elasticities:
        ranked = sorted(
            elasticities.items(),
            key=lambda item: abs(item[1]["final_size_fraction"])
            if np.isfinite(item[1]["final_size_fraction"]) else -1.0,
            reverse=True,
        )
        lines.append("")
        lines.append("Parameters ranked by influence on final epidemic size: "
                     + ", ".join(name for name, _ in ranked))
    return lines


def write_sensitivity_outputs(table, elasticities, baseline, csv_path, summary_path):
    """Write the sensitivity CSV table and the summary text file."""
    csv_path = Path(csv_path)
    summary_path = Path(summary_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(csv_path, index=False, float_format="%.6g")
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    lines = format_sensitivity(table, elasticities, baseline)
    summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return csv_path, summary_path


def latent_period_comparison(base_config, infectiousness_levels=(0.0, 0.5, 1.0)):
    """Compare SEIR outcomes for different infectiousness during the latent period.

    Level 0 means exposed individuals do not transmit (the classic SEIR assumption);
    level 1 means exposed individuals transmit as strongly as infectious ones.
    Returns a list of row dictionaries.
    """
    rows = []
    for level in infectiousness_levels:
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = float(level)
        metrics = run_seir_metrics(cfg)
        rows.append({"latent_infectiousness": float(level), **metrics})
    baseline = rows[0] if rows else None
    for row in rows:
        if baseline is not None and baseline["final_size_fraction"] != 0:
            row["final_size_vs_no_latent"] = (
                row["final_size_fraction"] / baseline["final_size_fraction"] - 1.0
            )
        else:
            row["final_size_vs_no_latent"] = float("nan")
    return rows


def format_latent_comparison(rows):
    """Return text lines for the latent-period infectiousness comparison."""
    lines = [
        "Comparison of SEIR models with and without infectiousness during incubation",
        "latent_infectiousness = 0 : exposed individuals are not infectious",
        "latent_infectiousness > 0 : exposed individuals transmit with that relative weight",
        "",
        f"{'eps':>6}{'R0':>10}{'peak I':>14}{'peak day':>10}{'final size':>13}{'vs eps=0':>12}",
    ]
    for row in rows:
        lines.append(
            f"{row['latent_infectiousness']:>6.2f}{row['R0_basic']:>10.4f}"
            f"{row['peak_infected']:>14.2f}{row['peak_day']:>10d}"
            f"{row['final_size_fraction']:>13.4f}{row['final_size_vs_no_latent']:>+12.4f}"
        )
    return lines


def write_latent_comparison(rows, path):
    """Write the latent-period comparison text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(format_latent_comparison(rows)) + "\n", encoding="utf-8")
    return path
