"""Sensitivity analysis, prediction error metrics, latent-period comparison and reports."""

import datetime
import logging
import os

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "r", "sigma", "gamma")
VARIATIONS = (-0.2, -0.1, 0.1, 0.2)


class ModelPredictionError:
    """Prediction error metrics for one model."""

    def __init__(self, model_name, mse, mae):
        self.model_name = model_name
        self.mse = float(mse)
        self.mae = float(mae)


def summarize_epidemic(result, population):
    """Peak, timing and final-size statistics of an SEIR-type simulation."""
    infected = result["I"]
    peak_idx = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_idx]),
        "peak_day": peak_idx,
        "final_recovered": float(result["R"][-1]),
        "final_size_fraction": float(result["R"][-1] / population),
        "max_exposed": float(np.max(result["E"])),
    }


def compute_error_metrics(observed, predicted):
    """Return (MSE, MAE) between observed and predicted series of equal length."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same shape")
    if obs.size == 0:
        raise ValueError("cannot compute error metrics on empty series")
    diff = pred - obs
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def run_sensitivity_analysis(base_config, csv_path, summary_path):
    """Vary each SEIR parameter by -20%, -10%, +10%, +20% and record the outcomes.

    Writes the full table to csv_path and an elasticity summary to summary_path.
    Returns the results DataFrame.
    """
    base_model = SEIRModel(dict(base_config))
    base_res = base_model.run_simulation()
    population = base_model.N
    base_sum = summarize_epidemic(base_res, population)
    rows = []

    def add_row(parameter, variation_pct, cfg, res):
        stats = summarize_epidemic(res, population)
        base_peak = base_sum["peak_infected"]
        base_final = base_sum["final_recovered"]
        rows.append({
            "parameter": parameter,
            "variation_pct": variation_pct,
            "value": float(cfg.get(parameter, np.nan)) if parameter != "baseline" else np.nan,
            "R0_basic": float(res["R0_basic"]),
            "peak_infected": stats["peak_infected"],
            "peak_day": stats["peak_day"],
            "final_recovered": stats["final_recovered"],
            "final_size_fraction": stats["final_size_fraction"],
            "max_exposed": stats["max_exposed"],
            "peak_change_pct": (stats["peak_infected"] - base_peak) / base_peak * 100.0
            if base_peak else 0.0,
            "final_size_change_pct": (stats["final_recovered"] - base_final) / base_final * 100.0
            if base_final else 0.0,
        })

    add_row("baseline", 0, base_config, base_res)
    for parameter in SENSITIVITY_PARAMETERS:
        for variation in VARIATIONS:
            cfg = dict(base_config)
            cfg[parameter] = float(base_config[parameter]) * (1.0 + variation)
            try:
                res = SEIRModel(cfg).run_simulation()
            except ValueError as exc:
                logger.warning("Sensitivity run %s %+d%% skipped: %s",
                               parameter, round(variation * 100), exc)
                continue
            add_row(parameter, int(round(variation * 100)), cfg, res)

    df = pd.DataFrame(rows)
    if df.isna().any().any():
        logger.warning("Sensitivity table contains NaN entries (baseline row excluded)")
    os.makedirs(os.path.dirname(csv_path), exist_ok=True)
    df.to_csv(csv_path, index=False, float_format="%.6g")

    lines = ["Sensitivity analysis summary (SEIR model)",
             f"Baseline R0 = {base_res['R0_basic']:.4f}, "
             f"peak infected = {base_sum['peak_infected']:.2f} "
             f"on day {base_sum['peak_day']}, "
             f"final recovered = {base_sum['final_recovered']:.2f}",
             "Elasticity = relative change of peak infected per relative change of the parameter",
             "(central difference using the +10% and -10% runs).", ""]
    for parameter in SENSITIVITY_PARAMETERS:
        sub = df[df["parameter"] == parameter]
        up = sub[sub["variation_pct"] == 10]
        down = sub[sub["variation_pct"] == -10]
        max_change = float(sub["peak_change_pct"].abs().max()) if len(sub) else 0.0
        if len(up) and len(down) and base_sum["peak_infected"] > 0:
            elasticity = ((float(up["peak_infected"].iloc[0]) - float(down["peak_infected"].iloc[0]))
                          / base_sum["peak_infected"]) / 0.2
        else:
            elasticity = float("nan")
        lines.append(f"{parameter}: elasticity of peak infected = {elasticity:.4f}; "
                     f"largest peak change over tested variations = {max_change:.2f}%")
    os.makedirs(os.path.dirname(summary_path), exist_ok=True)
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return df


def compare_model_predictions(entries, output_path):
    """Compute MSE and MAE for each (model_name, observed, predicted, target) entry.

    Writes the comparison table and a ranking to output_path and returns the errors.
    """
    if not entries:
        raise ValueError("no model predictions supplied for comparison")
    errors = []
    lines = ["Model prediction error comparison",
             f"{'model':<28}{'target':<22}{'MSE':>16}{'RMSE':>14}{'MAE':>14}"]
    for name, observed, predicted, target in entries:
        length = min(len(observed), len(predicted))
        mse, mae = compute_error_metrics(np.asarray(observed)[:length],
                                         np.asarray(predicted)[:length])
        errors.append(ModelPredictionError(name, mse, mae))
        lines.append(f"{name:<28}{target:<22}{mse:>16.4f}{np.sqrt(mse):>14.4f}{mae:>14.4f}")
    ranking = sorted(errors, key=lambda e: e.mse)
    lines.append("")
    lines.append("Ranking by MSE (best first): " + " < ".join(e.model_name for e in ranking))
    lines.append(f"Conclusion: {ranking[0].model_name} gives the smallest prediction error "
                 "among the compared models.")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return errors


def compare_latent_infectiousness(base_config, output_path, epsilon=0.5):
    """Compare SEIR runs with and without infectiousness during the latent period."""
    outcomes = {}
    for label, flag in (("without_latent_infectiousness", False),
                        ("with_latent_infectiousness", True)):
        cfg = dict(base_config, latent_infectious=flag, latent_infectiousness=epsilon)
        model = SEIRModel(cfg)
        res = model.run_simulation()
        summary = summarize_epidemic(res, model.N)
        summary["R0_basic"] = float(res["R0_basic"])
        outcomes[label] = summary
    without = outcomes["without_latent_infectiousness"]
    with_latent = outcomes["with_latent_infectiousness"]
    lines = ["Latent-period infectiousness comparison (SEIR model)",
             f"Relative infectiousness of exposed individuals (when enabled): {epsilon}",
             "",
             f"{'metric':<26}{'without':>16}{'with':>16}"]
    for key in ("R0_basic", "peak_infected", "peak_day", "max_exposed",
                "final_recovered", "final_size_fraction"):
        lines.append(f"{key:<26}{without[key]:>16.4f}{with_latent[key]:>16.4f}")
    base_peak = without["peak_infected"]
    change = ((with_latent["peak_infected"] - base_peak) / base_peak * 100.0) if base_peak else 0.0
    lines.append("")
    lines.append(f"Change in peak infected when latent infectiousness is included: {change:.2f}%")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return outcomes


def write_analysis_summary(path, title, sections):
    """Write a plain-text report. sections is a list of (heading, list_of_lines)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    stamp = datetime.datetime.now().isoformat(timespec="seconds")
    lines = [title, "=" * len(title), f"Generated at: {stamp}", ""]
    for heading, body in sections:
        lines.append(heading)
        lines.append("-" * len(heading))
        lines.extend(body if body else ["(no data available)"])
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path
