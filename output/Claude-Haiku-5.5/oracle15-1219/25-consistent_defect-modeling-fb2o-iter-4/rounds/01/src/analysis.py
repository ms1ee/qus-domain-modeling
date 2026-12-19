"""Model evaluation: sensitivity analysis, prediction errors, latent-period comparison,
spatial isolation comparison and the analysis summary report."""

import math
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel

SENSITIVITY_PARAMETERS = ("beta", "gamma", "sigma", "contact_rate")
PERTURBATIONS = (-0.2, -0.1, 0.0, 0.1, 0.2)


@dataclass
class PredictionErrorMetrics:
    """MSE and MAE of one model's predictions against observations."""

    model_name: str
    mse: float
    mae: float


def _merge_base(base_config):
    base = dict(SEIR_DEFAULTS)
    if base_config:
        base.update(base_config)
    return base


def summarize_epidemic(result):
    """Peak infectious count and day, and final recovered and susceptible counts."""
    infectious = np.asarray(result["I"], dtype=float)
    time = np.asarray(result["time"], dtype=float)
    peak_index = int(np.argmax(infectious))
    return {
        "peak_infectious": float(infectious[peak_index]),
        "peak_day": float(time[peak_index]),
        "final_recovered": float(result["R"][-1]),
        "final_susceptible": float(result["S"][-1]),
    }


def run_sensitivity_analysis(base_config=None, parameters=SENSITIVITY_PARAMETERS,
                             perturbations=PERTURBATIONS):
    """One-at-a-time perturbation of SEIR parameters.

    Returns:
        pandas.DataFrame with one row per (parameter, perturbation).
    """
    base = _merge_base(base_config)
    rows = []
    for name in parameters:
        if name not in base:
            raise KeyError(f"unknown sensitivity parameter '{name}'")
        base_value = float(base[name])
        for ratio in perturbations:
            cfg = dict(base)
            cfg[name] = base_value * (1.0 + ratio)
            result = SEIRModel(cfg).run_simulation()
            row = {
                "parameter_name": name,
                "perturbation_ratio": ratio,
                "parameter_value": cfg[name],
                "R0_basic": result["R0_basic"],
            }
            row.update(summarize_epidemic(result))
            rows.append(row)
    return pd.DataFrame(rows)


def compute_elasticities(df, step=0.1):
    """Elasticity of the peak infectious count with respect to each parameter.

    Computed from the central difference at +/- step perturbation:
    E = ((Y+ - Y-) / Y0) / (2 * step).
    """
    elasticities = {}
    for name, sub in df.groupby("parameter_name"):
        base = sub[np.isclose(sub["perturbation_ratio"], 0.0)]["peak_infectious"]
        up = sub[np.isclose(sub["perturbation_ratio"], step)]["peak_infectious"]
        down = sub[np.isclose(sub["perturbation_ratio"], -step)]["peak_infectious"]
        if base.empty or up.empty or down.empty or float(base.iloc[0]) == 0.0:
            elasticities[name] = math.nan
            continue
        y0 = float(base.iloc[0])
        elasticities[name] = (float(up.iloc[0]) - float(down.iloc[0])) / y0 / (2.0 * step)
    return elasticities


def write_sensitivity_outputs(df, elasticities, csv_path, summary_path):
    """Write the sensitivity CSV and a text summary."""
    os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
    df.to_csv(csv_path, index=False, float_format="%.6g")
    lines = ["SENSITIVITY ANALYSIS SUMMARY", "=" * 60,
             "Output metric: peak number of infectious individuals (SEIR model).",
             "Method: one-at-a-time perturbation of -20%..+20%.", "",
             f"{'Parameter':<16}{'Elasticity':>14}{'Peak I range':>30}"]
    for name, sub in df.groupby("parameter_name"):
        low = float(sub["peak_infectious"].min())
        high = float(sub["peak_infectious"].max())
        elas = elasticities.get(name, math.nan)
        elas_text = f"{elas:.4f}" if math.isfinite(elas) else "n/a"
        lines.append(f"{name:<16}{elas_text:>14}{f'{low:.1f} .. {high:.1f}':>30}")
    lines.append("")
    most = max(elasticities.items(), key=lambda kv: abs(kv[1]) if math.isfinite(kv[1]) else 0,
               default=None)
    if most is not None:
        lines.append(f"Most influential parameter on peak infection: {most[0]}")
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return csv_path, summary_path


def compare_prediction_errors(observed, predictions):
    """MSE and MAE of each model's predictions, sorted by MSE (best first)."""
    obs = np.asarray(observed, dtype=float)
    rows = []
    for name, pred in predictions.items():
        pred = np.asarray(pred, dtype=float)
        n = min(len(obs), len(pred))
        err = pred[:n] - obs[:n]
        rows.append(PredictionErrorMetrics(name, float(np.mean(err ** 2)),
                                           float(np.mean(np.abs(err)))))
    rows.sort(key=lambda r: r.mse)
    return rows


def write_model_comparison(rows, path, data_note=""):
    """Write the model prediction comparison table."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    lines = ["MODEL PREDICTION COMPARISON", "=" * 60,
             f"Data: {data_note}",
             "Metric target: active infectious cases (I).", "",
             f"{'Rank':<6}{'Model':<10}{'MSE':>22}{'MAE':>22}"]
    for rank, row in enumerate(rows, start=1):
        lines.append(f"{rank:<6}{row.model_name:<10}{row.mse:>22.4f}{row.mae:>22.4f}")
    if rows:
        lines.append("")
        lines.append(f"Best model by MSE: {rows[0].model_name}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def compare_latent_infectiousness(base_config=None):
    """Compare SEIR with and without infectiousness during the incubation period."""
    base = _merge_base(base_config)
    with_cfg = dict(base, include_latent_infectiousness=True)
    without_cfg = dict(base, include_latent_infectiousness=False)
    res_with = SEIRModel(with_cfg).run_simulation()
    res_without = SEIRModel(without_cfg).run_simulation()
    summary_with = summarize_epidemic(res_with)
    summary_without = summarize_epidemic(res_without)
    diff_I = res_with["I"] - res_without["I"]
    return {
        "peak_I_with_latent": summary_with["peak_infectious"],
        "peak_I_without_latent": summary_without["peak_infectious"],
        "peak_day_with_latent": summary_with["peak_day"],
        "peak_day_without_latent": summary_without["peak_day"],
        "final_R_with_latent": summary_with["final_recovered"],
        "final_R_without_latent": summary_without["final_recovered"],
        "final_size_difference": summary_with["final_recovered"]
        - summary_without["final_recovered"],
        "max_abs_difference_I": float(np.max(np.abs(diff_I))),
        "rmse_I": float(np.sqrt(np.mean(diff_I ** 2))),
        "R0_basic": res_with["R0_basic"],
    }


def write_latent_comparison(metrics, path):
    """Write the latent-period comparison results."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    lines = ["LATENT PERIOD INFECTIOUSNESS COMPARISON", "=" * 60,
             "Model A: exposed individuals are not infectious (classic SEIR).",
             "Model B: exposed individuals are infectious at a relative rate of 0.5.", ""]
    for key, value in metrics.items():
        lines.append(f"{key}: {value:.6g}")
    lines.append("")
    lines.append(f"latent_period_difference_metric (max |I_B - I_A|): "
                 f"{metrics['max_abs_difference_I']:.6g}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def compare_isolation_strategies(base_config, strategy_names):
    """Run the spatial model with each isolation strategy and summarise the outcome."""
    rows = []
    for name in strategy_names:
        cfg = dict(base_config)
        cfg["strategy"] = name
        model = SpatialBrownianModel(cfg)
        res = model.run_simulation()
        peak_index = int(np.argmax(res["I"]))
        total = float(model.num_individuals)
        rows.append({
            "strategy": name,
            "peak_infectious": float(res["I"][peak_index]),
            "peak_time": float(res["time"][peak_index]),
            "final_recovered": float(res["R"][-1]),
            "cumulative_infected": total - float(res["S"][-1]),
            "mean_isolated": float(np.mean(res["isolated"])),
        })
    return rows


def write_rows_as_text(rows, path, title):
    """Write a list of dictionaries as an aligned text table."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    lines = [title, "=" * 60]
    for row in rows:
        lines.append("-" * 60)
        for key, value in row.items():
            text = f"{value:.4f}" if isinstance(value, float) else str(value)
            lines.append(f"{key:<24}{text}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def _fmt(value, digits=4):
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return "inf" if math.isinf(value) else f"{value:.{digits}f}"
    return str(value)


def build_analysis_summary(context):
    """Build the analysis summary report text.

    Args:
        context: dict with optional keys "sir", "seir", "iso", "estimates",
            "comparison", "elasticities", "latent", "spatial", "data_note".
            Missing sections are reported as not available.
    """
    lines = ["ANALYSIS SUMMARY", "=" * 70, ""]

    lines.append("1. Model fit assessment")
    sir = context.get("sir")
    seir = context.get("seir")
    iso = context.get("iso")
    if sir:
        lines.append(f"   SIR: R0 = beta/gamma = {_fmt(sir.get('R0'))}; "
                     f"final susceptible = {_fmt(sir.get('final_S'), 1)}; "
                     f"peak infectious = {_fmt(sir.get('peak_I'), 1)}")
    else:
        lines.append("   SIR: not available")
    if seir:
        lines.append(f"   SEIR: R0 = {_fmt(seir.get('R0_basic'))}; "
                     f"peak infectious = {_fmt(seir.get('peak_I'), 1)} on day "
                     f"{_fmt(seir.get('peak_day'), 0)}")
    else:
        lines.append("   SEIR: not available")
    if iso:
        lines.append(f"   Isolation model: peak I without isolation = "
                     f"{_fmt(iso.get('peak_I_no_isolation'), 1)}, with isolation = "
                     f"{_fmt(iso.get('peak_I_isolation'), 1)}")
    else:
        lines.append("   Isolation model: not available")
    lines.append("")

    lines.append("2. Parameter estimation results")
    estimates = context.get("estimates")
    if estimates:
        for r in estimates:
            lines.append(f"   {r.model_name}: beta={_fmt(r.fitted_beta, 6)}, "
                         f"gamma={_fmt(r.fitted_gamma, 6)}, sigma={_fmt(r.fitted_sigma, 6)}, "
                         f"RMSE={_fmt(r.error, 2)}, MAE={_fmt(r.mae, 2)}")
    else:
        lines.append("   not available (data missing or estimation failed)")
    lines.append("")

    lines.append("3. Prediction accuracy analysis")
    comparison = context.get("comparison")
    if comparison:
        for row in comparison:
            lines.append(f"   {row.model_name}: MSE={_fmt(row.mse, 2)}, MAE={_fmt(row.mae, 2)}")
        lines.append(f"   Best model by MSE: {comparison[0].model_name}")
    else:
        lines.append("   not available")
    lines.append("")

    lines.append("4. Sensitivity analysis results")
    elasticities = context.get("elasticities")
    if elasticities:
        for name, value in elasticities.items():
            lines.append(f"   elasticity of peak infection w.r.t. {name}: {_fmt(value)}")
    else:
        lines.append("   not available")
    lines.append("")

    lines.append("5. Model comparison conclusions")
    latent = context.get("latent")
    if latent:
        lines.append(f"   Latent-period infectiousness changes the peak infectious count by "
                     f"{_fmt(latent['peak_I_with_latent'] - latent['peak_I_without_latent'], 2)}"
                     f" individuals.")
    spatial = context.get("spatial")
    if spatial:
        lines.append("   Spatial isolation strategies (peak infectious / cumulative infected):")
        for row in spatial:
            lines.append(f"     {row['strategy']}: {_fmt(row['peak_infectious'], 1)} / "
                         f"{_fmt(row['cumulative_infected'], 1)}")
    if context.get("data_note"):
        lines.append(f"   Data note: {context['data_note']}")
    lines.append("")
    return "\n".join(lines)


def write_analysis_summary(context, path):
    """Write the analysis summary report to a file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(build_analysis_summary(context))
    return path
