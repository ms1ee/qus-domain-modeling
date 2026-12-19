"""Prediction error metrics, model comparison, latent-period and sensitivity studies."""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from parameter_estimation import (fit_seir, fit_si, fit_sir, simulate_seir,
                                  simulate_si, simulate_sir)

LOGGER = logging.getLogger(__name__)
LATENT_INFECTIOUSNESS_LEVELS = (0.0, 0.5, 1.0)
SENSITIVE_PARAMETERS = ("beta", "sigma", "gamma")


def compute_errors(observed, predicted):
    """Return MSE, MAE and RMSE between observed and predicted arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted arrays must have the same shape")
    if obs.size == 0:
        raise ValueError("cannot compute errors on empty arrays")
    diff = pred - obs
    mse = float(np.mean(diff ** 2))
    return {"mse": mse, "mae": float(np.mean(np.abs(diff))), "rmse": float(np.sqrt(mse))}


def _write_lines(path, lines):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def evaluate_predictive_accuracy(I_obs, R_obs, N, E0, holdout_days, output_path):
    """Fit SI, SIR and SEIR on a training window and compare predictions.

    Errors are reported for the training fit, the held-out forecast window and the full series.
    """
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    n = len(I_obs)
    if holdout_days <= 0 or n - holdout_days < 5:
        raise ValueError("holdout_days must leave at least 5 training points")
    train = n - holdout_days

    si_fit = fit_si(I_obs[:train], N)
    sir_fit = fit_sir(I_obs[:train], R_obs[:train], N)
    seir_fit = fit_seir(I_obs[:train], R_obs[:train], N, E0)

    p = si_fit["params"]
    init = si_fit["initial"]
    predictions = {"SI": simulate_si(p["beta"], N, init["S0"], init["I0"], n)["I"]}

    p = sir_fit["params"]
    init = sir_fit["initial"]
    predictions["SIR"] = simulate_sir(p["beta"], p["gamma"], N, init["I0"], init["R0"], n)["I"]

    p = seir_fit["params"]
    init = seir_fit["initial"]
    predictions["SEIR"] = simulate_seir(p["beta"], p["sigma"], p["gamma"], N,
                                        init["E0"], init["I0"], init["R0"], n)["I"]

    rows = []
    for name, pred in predictions.items():
        fit_err = compute_errors(I_obs[:train], pred[:train])
        fc_err = compute_errors(I_obs[train:], pred[train:])
        full_err = compute_errors(I_obs, pred)
        rows.append({
            "model": name,
            "fit_mse": fit_err["mse"], "fit_mae": fit_err["mae"],
            "forecast_mse": fc_err["mse"], "forecast_mae": fc_err["mae"],
            "full_mse": full_err["mse"], "full_mae": full_err["mae"],
        })

    best = min(rows, key=lambda row: row["forecast_mse"])
    lines = [
        "Model comparison: predictions of active infections I",
        f"Observations = {n}, training points = {train}, holdout (forecast) days = {holdout_days}",
        "",
        f"{'Model':<8}{'FitMSE':>14}{'FitMAE':>14}{'FcstMSE':>14}{'FcstMAE':>14}"
        f"{'FullMSE':>14}{'FullMAE':>14}",
    ]
    for row in rows:
        lines.append(f"{row['model']:<8}{row['fit_mse']:>14.2f}{row['fit_mae']:>14.2f}"
                     f"{row['forecast_mse']:>14.2f}{row['forecast_mae']:>14.2f}"
                     f"{row['full_mse']:>14.2f}{row['full_mae']:>14.2f}")
    lines += ["", f"Best model by forecast MSE: {best['model']}"]
    _write_lines(output_path, lines)
    return {"rows": rows, "best_model": best["model"],
            "fits": {"SI": si_fit, "SIR": sir_fit, "SEIR": seir_fit}}


def compare_latent_infectiousness(seir_fit, I_obs, R_obs, N, output_path):
    """Compare SEIR outputs with exposed individuals non-infectious versus infectious."""
    p = seir_fit["params"]
    init = seir_fit["initial"]
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    n = len(I_obs)
    rows = []
    for eps in LATENT_INFECTIOUSNESS_LEVELS:
        sim = simulate_seir(p["beta"], p["sigma"], p["gamma"], N,
                            init["E0"], init["I0"], init["R0"], n, eps=eps)
        err_i = compute_errors(I_obs, sim["I"])
        err_r = compute_errors(R_obs, sim["R"])
        rows.append({
            "relative_infectiousness": eps,
            "peak_I": float(np.max(sim["I"])),
            "peak_day": int(np.argmax(sim["I"])),
            "final_size": float(N - sim["S"][-1]),
            "mse_I": err_i["mse"], "mae_I": err_i["mae"],
            "mse_R": err_r["mse"], "mae_R": err_r["mae"],
        })
    lines = [
        "Latent-period infectiousness comparison (SEIR, parameters from fit)",
        "relative_infectiousness = 0 means exposed individuals do not transmit.",
        "",
        f"{'eps':>6}{'peak_I':>14}{'peak_day':>10}{'final_size':>16}"
        f"{'MSE_I':>16}{'MAE_I':>12}{'MSE_R':>16}{'MAE_R':>12}",
    ]
    for row in rows:
        lines.append(f"{row['relative_infectiousness']:>6.2f}{row['peak_I']:>14.1f}"
                     f"{row['peak_day']:>10d}{row['final_size']:>16.1f}"
                     f"{row['mse_I']:>16.2f}{row['mae_I']:>12.2f}"
                     f"{row['mse_R']:>16.2f}{row['mae_R']:>12.2f}")
    _write_lines(output_path, lines)
    return rows


def run_sensitivity_analysis(base_config, perturbations, csv_path, summary_path,
                             index_perturbation=0.1):
    """One-at-a-time sensitivity of SEIR outputs to beta, sigma and gamma."""
    base = dict(base_config)
    records = []

    def run(name, factor):
        cfg = dict(base)
        if name is not None:
            cfg[name] = base[name] * (1.0 + factor)
        result = SEIRModel(cfg).run_simulation()
        n_pop = float(cfg["N"])
        record = {
            "parameter": name if name is not None else "baseline",
            "factor": factor,
            "value": float(cfg[name]) if name is not None else float("nan"),
            "peak_I": float(np.max(result["I"])),
            "peak_day": int(np.argmax(result["I"])),
            "final_R": float(result["R"][-1]),
            "attack_rate": float((n_pop - result["S"][-1]) / n_pop),
        }
        records.append(record)

    run(None, 0.0)
    for name in SENSITIVE_PARAMETERS:
        for factor in perturbations:
            run(name, float(factor))

    df = pd.DataFrame(records)
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False)

    base_row = df[df["parameter"] == "baseline"].iloc[0]
    indices = {}
    for name in SENSITIVE_PARAMETERS:
        subset = df[df["parameter"] == name]
        plus = subset[(subset["factor"] - index_perturbation).abs() < 1e-9]
        minus = subset[(subset["factor"] + index_perturbation).abs() < 1e-9]
        if plus.empty or minus.empty:
            continue
        indices[name] = {}
        d_param = float(plus["value"].iloc[0] - minus["value"].iloc[0])
        for metric in ("peak_I", "final_R", "attack_rate"):
            y0 = float(base_row[metric])
            d_out = float(plus[metric].iloc[0] - minus[metric].iloc[0])
            if y0 != 0.0 and d_param != 0.0:
                indices[name][metric] = (d_out / y0) / (d_param / float(base[name]))
            else:
                indices[name][metric] = float("nan")

    lines = [
        "Sensitivity analysis of the SEIR model",
        f"Baseline: beta={base['beta']}, sigma={base['sigma']}, gamma={base['gamma']}",
        f"Perturbation factors: {list(perturbations)}",
        f"Baseline peak infected = {base_row['peak_I']:.2f} on day {int(base_row['peak_day'])}",
        f"Baseline final recovered = {base_row['final_R']:.2f}",
        "",
        f"Normalised sensitivity indices (central difference, +/-{index_perturbation}):",
    ]
    for name, metrics in indices.items():
        text = ", ".join(f"{m}={v:.4f}" for m, v in metrics.items())
        lines.append(f"  {name}: {text}")
    lines.append("Interpretation: |index| > 1 means the output is elastic to the parameter.")
    _write_lines(summary_path, lines)
    return {"table": df, "indices": indices}


def write_analysis_summary(path, context):
    """Write the consolidated analysis report (output/reports/analysis_summary.txt)."""
    lines = ["ANALYSIS SUMMARY", "=" * 60, ""]
    lines += ["1. Pipeline status"]
    for stage, status in context.get("status", {}).items():
        lines.append(f"   - {stage}: {status}")
    lines.append("")

    lines += ["2. Model fit assessment"]
    lines += [f"   {item}" for item in context.get("fit_lines", ["not available"])]
    lines.append("")

    lines += ["3. Parameter estimation results"]
    estimation = context.get("estimation")
    if estimation:
        for key in ("SIR", "SEIR"):
            fit = estimation.get(key)
            if fit:
                params = ", ".join(f"{k}={v:.5f}" for k, v in fit["params"].items())
                lines.append(f"   {key}: {params}; R0={fit.get('R0', float('nan')):.4f}")
    else:
        lines.append("   not available")
    lines.append("")

    lines += ["4. Prediction accuracy analysis"]
    accuracy = context.get("accuracy")
    if accuracy:
        for row in accuracy["rows"]:
            lines.append(f"   {row['model']}: forecast MSE={row['forecast_mse']:.2f}, "
                         f"forecast MAE={row['forecast_mae']:.2f}")
        lines.append(f"   Best model by forecast MSE: {accuracy['best_model']}")
    else:
        lines.append("   not available")
    lines.append("")

    lines += ["5. Sensitivity analysis results"]
    lines += [f"   {item}" for item in context.get("sensitivity_lines", ["not available"])]
    lines.append("")

    lines += ["6. Isolation and spatial results"]
    lines += [f"   {item}" for item in context.get("isolation_lines", [])]
    lines += [f"   {item}" for item in context.get("spatial_lines", [])]
    lines.append("")

    lines += ["7. Model comparison conclusions"]
    lines += [f"   {item}" for item in context.get("conclusions", ["not available"])]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
