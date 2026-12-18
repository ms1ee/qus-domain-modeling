"""Prediction error metrics, model comparison, sensitivity and latent-period analysis."""

from pathlib import Path

import numpy as np
import pandas as pd

from config import DEFAULT_SEIR_CONFIG
from models.seir_model import SEIRModel
from validation import check_positive

LATENT_LEVELS = (0.0, 0.5, 1.0)
RELATIVE_CHANGES = (-0.2, -0.1, 0.1, 0.2)
SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma")


def _paired(observed, predicted):
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same length")
    if obs.size == 0:
        raise ValueError("empty series given to error metric")
    return obs, pred


def mean_squared_error(observed, predicted):
    """Mean squared error between observed and predicted series."""
    obs, pred = _paired(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def mean_absolute_error(observed, predicted):
    """Mean absolute error between observed and predicted series."""
    obs, pred = _paired(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


def compare_models(observed_i, observed_r, predictions):
    """Compute MSE and MAE of I and R for each named prediction.

    predictions: dict name -> {"I": array, "R": array}. Returns a list of row dicts.
    """
    rows = []
    for name, pred in predictions.items():
        rows.append({
            "model": name,
            "MSE_I": mean_squared_error(observed_i, pred["I"]),
            "MAE_I": mean_absolute_error(observed_i, pred["I"]),
            "MSE_R": mean_squared_error(observed_r, pred["R"]),
            "MAE_R": mean_absolute_error(observed_r, pred["R"]),
        })
    return rows


def write_model_comparison(rows, path):
    """Write the model comparison table and a conclusion to a text file."""
    if not rows:
        raise ValueError("no model comparison rows to write")
    lines = [
        "Model prediction error comparison",
        "Observed series: daily infectious (I) and removed (R) counts, Hubei Province",
        "",
        f"{'model':<24}{'MSE_I':>16}{'MAE_I':>14}{'MSE_R':>16}{'MAE_R':>14}",
    ]
    for row in rows:
        lines.append(f"{row['model']:<24}{row['MSE_I']:>16.4e}{row['MAE_I']:>14.2f}"
                     f"{row['MSE_R']:>16.4e}{row['MAE_R']:>14.2f}")
    best = min(rows, key=lambda r: r["MSE_I"] + r["MSE_R"])
    lines += ["", f"Conclusion: {best['model']} has the smallest combined MSE (I + R) "
                  "and is the most accurate of the compared models."]
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def epidemic_metrics(result, population):
    """Peak infectious count, peak day, final removed count and total infected."""
    infected = np.asarray(result["I"], dtype=float)
    peak_index = int(np.argmax(infected))
    return {
        "peak_I": float(infected[peak_index]),
        "peak_day": float(peak_index),
        "final_R": float(np.asarray(result["R"], dtype=float)[-1]),
        "total_infected": float(population - np.asarray(result["S"], dtype=float)[-1]),
    }


def _seir_metrics(config):
    model = SEIRModel(config)
    result = model.run_simulation()
    metrics = epidemic_metrics(result, model.N)
    metrics["R0_basic"] = float(config["beta"]) / float(config["gamma"])
    return metrics


def run_sensitivity_analysis(base_config=None, parameters=SENSITIVITY_PARAMETERS,
                             relative_changes=RELATIVE_CHANGES):
    """Vary each parameter by the given relative changes and record SEIR outcomes.

    The elasticity of the total number infected with respect to each parameter is
    (dY/Y0) / (dp/p0), estimated between the smallest and largest relative change.
    Returns a pandas DataFrame.
    """
    base = dict(DEFAULT_SEIR_CONFIG if base_config is None else base_config)
    base_total = _seir_metrics(base)["total_infected"]
    lo, hi = min(relative_changes), max(relative_changes)
    rows = []
    for name in parameters:
        if name not in base:
            raise ValueError(f"unknown sensitivity parameter '{name}'")
        p0 = check_positive(name, base[name])
        totals = {}
        for change in relative_changes:
            cfg = dict(base)
            cfg[name] = p0 * (1.0 + change)
            metrics = _seir_metrics(cfg)
            totals[change] = metrics["total_infected"]
            rows.append({"parameter": name, "relative_change": change, "value": cfg[name],
                         **metrics})
        if base_total > 0 and hi != lo:
            elasticity = (totals[hi] - totals[lo]) / base_total / (hi - lo)
        else:
            elasticity = float("nan")
        for row in rows:
            if row["parameter"] == name:
                row["elasticity_total_infected"] = elasticity
    return pd.DataFrame(rows)


def write_sensitivity_outputs(df, csv_path, summary_path):
    """Write the sensitivity table (CSV) and a plain-text summary of elasticities."""
    csv_out = Path(csv_path)
    csv_out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_out, index=False, float_format="%.6g")
    lines = ["Sensitivity analysis summary (SEIR model)", ""]
    for name, group in df.groupby("parameter", sort=False):
        elasticity = group["elasticity_total_infected"].iloc[0]
        if np.isnan(elasticity):
            level = "undefined"
        elif abs(elasticity) >= 1.0:
            level = "high"
        elif abs(elasticity) >= 0.3:
            level = "moderate"
        else:
            level = "low"
        lines.append(f"{name}: elasticity of total infected = {elasticity:.4f} ({level})")
    lines.append("")
    lines.append("Elasticity > 0 means increasing the parameter increases total infections.")
    Path(summary_path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return csv_out


def run_latent_period_comparison(base_config=None, infectiousness_levels=LATENT_LEVELS):
    """Compare SEIR runs where exposed individuals transmit at different relative levels."""
    base = dict(DEFAULT_SEIR_CONFIG if base_config is None else base_config)
    rows = []
    for level in infectiousness_levels:
        cfg = dict(base, latent_infectiousness=float(level))
        model = SEIRModel(cfg)
        result = model.run_simulation()
        metrics = epidemic_metrics(result, model.N)
        rows.append({
            "latent_infectiousness": float(level),
            "label": "non-infectious incubation" if level == 0 else "infectious incubation",
            "R0_basic": result["R0_basic"],
            **metrics,
        })
    reference = rows[0]["total_infected"]
    for row in rows:
        row["total_infected_diff_vs_baseline"] = row["total_infected"] - reference
    return rows


def write_latent_period_comparison(rows, path):
    """Write the latent-period comparison table to a text file."""
    if not rows:
        raise ValueError("no latent-period rows to write")
    lines = [
        "Infectiousness during the incubation period: comparison",
        "Relative infectiousness of exposed individuals is varied; others are fixed.",
        "",
        f"{'label':<26}{'eps':>6}{'peak_I':>12}{'peak_day':>10}{'final_R':>12}"
        f"{'total_inf':>12}{'diff_vs_0':>12}",
    ]
    for row in rows:
        lines.append(f"{row['label']:<26}{row['latent_infectiousness']:>6.2f}"
                     f"{row['peak_I']:>12.2f}{row['peak_day']:>10.0f}"
                     f"{row['final_R']:>12.2f}{row['total_infected']:>12.2f}"
                     f"{row['total_infected_diff_vs_baseline']:>12.2f}")
    most = max(rows, key=lambda r: r["total_infected"])
    lines += ["", f"Largest total infections: eps = {most['latent_infectiousness']:.2f}. "
                  "Infectiousness during incubation increases the epidemic size."]
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def write_analysis_summary(summary, path):
    """Write the brief analysis report covering fit, estimation, accuracy and comparisons."""
    lines = ["ANALYSIS SUMMARY", "=" * 60, "", "1. Model fit assessment"]
    estimates = summary.get("estimates") or []
    if not estimates:
        lines.append("   Data-driven fit not available (see warnings in the console).")
    for est in estimates:
        r2 = est["r2_I"]
        quality = "good" if r2 >= 0.9 else "moderate" if r2 >= 0.6 else "poor"
        lines.append(f"   {est['model']}: R^2(I) = {r2:.4f} ({quality}), "
                     f"RMSE(I) = {est['rmse_I']:.2f}, RMSE(R) = {est['rmse_R']:.2f}, "
                     f"converged = {est['success']}")
    lines += ["", "2. Parameter estimation results"]
    for est in estimates:
        for name, value in est["parameters"].items():
            lines.append(f"   {est['model']} {name} = {value:.6g} "
                         f"(standard error {est['std_errors'][name]:.3g})")
        lines.append(f"   {est['model']} R0 (beta/gamma) = {est['R0']:.4f}")
    if "sir_R0" in summary:
        lines.append(f"   Default SIR basic reproduction number R0 = {summary['sir_R0']:.4f}")
    if "seir_R0" in summary:
        lines.append(f"   Default SEIR basic reproduction number R0 = {summary['seir_R0']:.4f}")
    lines += ["", "3. Prediction accuracy"]
    rows = summary.get("comparison_rows") or []
    if not rows:
        lines.append("   Model comparison not available.")
    for row in rows:
        lines.append(f"   {row['model']}: MSE_I = {row['MSE_I']:.4e}, MAE_I = {row['MAE_I']:.2f}, "
                     f"MSE_R = {row['MSE_R']:.4e}, MAE_R = {row['MAE_R']:.2f}")
    lines += ["", "4. Sensitivity analysis results"]
    sensitivity = summary.get("sensitivity")
    if sensitivity is not None and len(sensitivity):
        for name, group in sensitivity.groupby("parameter", sort=False):
            lines.append(f"   {name}: elasticity = "
                         f"{group['elasticity_total_infected'].iloc[0]:.4f}")
    else:
        lines.append("   Sensitivity analysis not available.")
    lines += ["", "5. Model comparison conclusions"]
    if rows:
        best = min(rows, key=lambda r: r["MSE_I"] + r["MSE_R"])
        lines.append(f"   Best prediction accuracy: {best['model']}.")
    isolation = summary.get("isolation") or {}
    if isolation:
        base_peak = isolation["peak_I_baseline"]
        iso_peak = isolation["peak_I_isolation"]
        reduction = (base_peak - iso_peak) / base_peak * 100.0 if base_peak > 0 else 0.0
        lines.append(f"   Isolation model: peak infectious reduced from {base_peak:.1f} to "
                     f"{iso_peak:.1f} ({reduction:.1f}% reduction).")
    spatial = summary.get("spatial") or {}
    if spatial:
        lines.append(f"   Spatial model: peak infectious {spatial['peak_I_with']:.1f} with "
                     f"isolation vs {spatial['peak_I_without']:.1f} without isolation.")
    latent = summary.get("latent_rows") or []
    if latent:
        lines.append(f"   Latent period: total infections {latent[0]['total_infected']:.2f} "
                     f"(non-infectious) vs {latent[-1]['total_infected']:.2f} "
                     f"(infectious incubation).")
    data_issues = summary.get("data_issues") or []
    lines += ["", "6. Data quality notes"]
    if data_issues:
        lines += [f"   - {issue}" for issue in data_issues]
    else:
        lines.append("   No data issues recorded.")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out
