"""Model evaluation: sensitivity analysis, prediction errors, latent-period,
isolation and spatial-strategy comparisons."""

import csv
import logging
import math
import os
from dataclasses import dataclass

import numpy as np

from config import DEFAULT_PARAMS, ensure_dir, merge_config
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = {"SIR": ("beta", "gamma"), "SEIR": ("beta", "sigma", "gamma", "r")}

SPATIAL_STRATEGIES = {
    "no_isolation": (0.0, 0.0),
    "exposed_isolation_only": (1.0 / 5.0, 0.0),
    "infectious_isolation_only": (0.0, 1.0 / 3.0),
    "combined_isolation": (1.0 / 5.0, 1.0 / 3.0),
}


@dataclass
class PredictionError:
    """Mean squared and mean absolute error of one model."""

    modelName: str
    mse: float
    mae: float


def compute_prediction_errors(observed, predicted):
    """Return (MSE, MAE) between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    diff = pred - obs
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def summarize_epidemic(time, infected, recovered):
    """Peak infected count, day of peak and final recovered count."""
    infected = np.asarray(infected, dtype=float)
    peak = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak]),
        "peak_day": float(np.asarray(time, dtype=float)[peak]),
        "final_recovered": float(np.asarray(recovered, dtype=float)[-1]),
    }


def _sensitivity_index(y_minus, y_plus, y_base, relative_change):
    """Normalized sensitivity (dY/Y) / (dp/p); NaN when undefined."""
    if y_base == 0 or relative_change == 0 or not math.isfinite(relative_change):
        return float("nan")
    return ((y_plus - y_minus) / y_base) / relative_change


def _run_sensitivity_case(model_name, overrides):
    if model_name == "SIR":
        model = SIRModel(overrides)
        out = model.run_simulation()
        r0 = model.basic_reproduction_number
    else:
        model = SEIRModel(overrides)
        out = model.run_simulation()
        r0 = out["R0_basic"]
    summary = summarize_epidemic(out["time"], out["I"], out["R"])
    summary["basic_reproduction_number"] = float(r0)
    return summary


def run_sensitivity_analysis(csv_path, summary_path, perturbation=0.1):
    """Vary each key parameter by +/- perturbation and record output changes.

    Writes a CSV with one row per (model, parameter, case) and a text summary
    of normalized sensitivity indices.  Returns the list of index dictionaries.
    """
    ensure_dir(os.path.dirname(os.path.abspath(csv_path)))
    header = [
        "model", "parameter", "case", "parameter_value", "peak_infected",
        "peak_day", "final_recovered", "basic_reproduction_number",
        "sensitivity_peak", "sensitivity_final",
    ]
    rows = []
    indices = []
    for model_name, names in SENSITIVITY_PARAMETERS.items():
        base_cfg = DEFAULT_PARAMS[model_name]
        base_summary = _run_sensitivity_case(model_name, {})
        for name in names:
            base_value = float(base_cfg[name])
            cases = {}
            for case, factor in (("minus", 1 - perturbation), ("baseline", 1.0), ("plus", 1 + perturbation)):
                value = base_value * factor
                overrides = {} if case == "baseline" else {name: value}
                summary = base_summary if case == "baseline" else _run_sensitivity_case(model_name, overrides)
                cases[case] = (value, summary)
            relative = (cases["plus"][0] - cases["minus"][0]) / base_value if base_value else float("nan")
            s_peak = _sensitivity_index(
                cases["minus"][1]["peak_infected"], cases["plus"][1]["peak_infected"],
                base_summary["peak_infected"], relative)
            s_final = _sensitivity_index(
                cases["minus"][1]["final_recovered"], cases["plus"][1]["final_recovered"],
                base_summary["final_recovered"], relative)
            indices.append({"model": model_name, "parameter": name,
                            "sensitivity_peak": s_peak, "sensitivity_final": s_final})
            for case in ("minus", "baseline", "plus"):
                value, summary = cases[case]
                rows.append([
                    model_name, name, case, f"{value:.6g}",
                    f"{summary['peak_infected']:.4f}", f"{summary['peak_day']:.1f}",
                    f"{summary['final_recovered']:.4f}",
                    f"{summary['basic_reproduction_number']:.6g}",
                    f"{s_peak:.6f}" if case == "plus" else "",
                    f"{s_final:.6f}" if case == "plus" else "",
                ])

    with open(csv_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)

    lines = [
        "Sensitivity analysis summary",
        f"Perturbation: +/-{perturbation * 100:.0f}% of each baseline value",
        "Index = (relative change of output) / (relative change of parameter)",
        "",
    ]
    for item in indices:
        magnitude = abs(item["sensitivity_peak"]) if math.isfinite(item["sensitivity_peak"]) else float("nan")
        influence = "high" if magnitude > 1 else "moderate" if magnitude > 0.2 else "low"
        lines.append(
            f"{item['model']} {item['parameter']}: peak-infected index={item['sensitivity_peak']:.4f}, "
            f"final-size index={item['sensitivity_final']:.4f} ({influence} influence on peak)"
        )
    ensure_dir(os.path.dirname(os.path.abspath(summary_path)))
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return indices


def run_latent_period_comparison(output_path, epsilons=(0.0, 1.0)):
    """Compare SEIR outcomes with and without infectiousness during the latent period.

    epsilon = 0 : exposed individuals do not transmit (classic SEIR)
    epsilon = 1 : exposed individuals transmit as strongly as infectious ones
    Returns a list of dictionaries with the outcome for each epsilon.
    """
    results = []
    lines = ["Latent-period infectiousness comparison (SEIR)", ""]
    for eps in epsilons:
        model = SEIRModel({"epsilon": float(eps)})
        out = model.run_simulation()
        summary = summarize_epidemic(out["time"], out["I"], out["R"])
        summary["epsilon"] = float(eps)
        summary["final_size"] = float(out["R"][-1])
        summary["peak_exposed"] = float(np.max(out["E"]))
        results.append(summary)
        label = ("exposed individuals not infectious" if eps == 0
                 else f"exposed infectiousness factor {eps:g}")
        lines.append(
            f"{label} (epsilon={eps:g}): peak infected={summary['peak_infected']:.2f} "
            f"at day {summary['peak_day']:.0f}, final recovered={summary['final_recovered']:.2f}, "
            f"peak exposed={summary['peak_exposed']:.2f}"
        )
    if len(results) >= 2:
        base, other = results[0], results[-1]
        lines.append("")
        lines.append(f"Difference in peak infected (infectious latent minus non-infectious): "
                     f"{other['peak_infected'] - base['peak_infected']:.2f}")
        lines.append(f"Difference in final size: {other['final_size'] - base['final_size']:.2f}")
        lines.append(f"Peak-day shift: {other['peak_day'] - base['peak_day']:.1f} days")
    ensure_dir(os.path.dirname(os.path.abspath(output_path)))
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return results


def run_isolation_comparison(config=None):
    """Solve the isolation model and the same model without isolation measures.

    The baseline sets q, alpha, lambda_val and deltaH to 0 (no isolation); all
    other parameters, including hospitalisation, are unchanged.
    Returns {"time", "baseline", "isolated"} with trajectory dictionaries.
    """
    isolated_model = IsolationSEIRModel(config)
    isolated_cfg = dict(isolated_model.config)
    isolated = isolated_model.solve_ode()

    baseline_cfg = dict(isolated_cfg)
    baseline_cfg.update({"q": 0.0, "alpha": 0.0, "lambda_val": 0.0, "deltaH": 0.0})
    baseline_model = IsolationSEIRModel(baseline_cfg)
    baseline = baseline_model.solve_ode()
    return {"time": isolated["time"], "baseline": baseline, "isolated": isolated}


def run_spatial_strategy_comparison(csv_path, runs=2, base_config=None):
    """Compare isolation strategies on the spatial model (averaged over runs).

    Returns a list of dictionaries with mean peak infected, mean final recovered
    and mean peak number of isolated individuals per strategy.
    """
    ensure_dir(os.path.dirname(os.path.abspath(csv_path)))
    rows = []
    for name, (v1, v2) in SPATIAL_STRATEGIES.items():
        peaks, finals, isolated_peaks = [], [], []
        for run in range(runs):
            cfg = merge_config(DEFAULT_PARAMS["SPATIAL"], base_config)
            cfg.update({"v1": v1, "v2": v2, "seed": 1000 + run})
            out = SpatialBrownianModel(cfg).run_simulation()
            peaks.append(float(out["I"].max()))
            finals.append(float(out["R"][-1]))
            isolated_peaks.append(float(out["isolated"].max()))
        rows.append({
            "strategy": name, "v1": v1, "v2": v2,
            "mean_peak_infected": float(np.mean(peaks)),
            "mean_final_recovered": float(np.mean(finals)),
            "mean_peak_isolated": float(np.mean(isolated_peaks)),
        })

    with open(csv_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["strategy", "v1", "v2", "mean_peak_infected",
                         "mean_final_recovered", "mean_peak_isolated"])
        for row in rows:
            writer.writerow([row["strategy"], f"{row['v1']:.4f}", f"{row['v2']:.4f}",
                             f"{row['mean_peak_infected']:.2f}",
                             f"{row['mean_final_recovered']:.2f}",
                             f"{row['mean_peak_isolated']:.2f}"])
    return rows


def run_model_comparison(observed_I, observed_R, predictions, output_path):
    """Compute MSE and MAE for each model's predicted series.

    predictions: {model_name: {"I": array, optional "R": array}}
    Returns a list of PredictionError (infectious-count errors).  The file
    output_path lists errors for every variable and names the best model.
    """
    errors = []
    lines = ["Model prediction comparison", ""]
    for model_name, pred in predictions.items():
        if "I" in pred:
            mse, mae = compute_prediction_errors(observed_I, pred["I"])
            errors.append(PredictionError(model_name, mse, mae))
            lines.append(f"{model_name} (infectious I): MSE={mse:.4f}, MAE={mae:.4f}")
        if "R" in pred and observed_R is not None:
            mse_r, mae_r = compute_prediction_errors(observed_R, pred["R"])
            lines.append(f"{model_name} (removed R): MSE={mse_r:.4f}, MAE={mae_r:.4f}")
    if errors:
        best = min(errors, key=lambda item: item.mse)
        lines.append("")
        lines.append(f"Best model by MSE on infectious counts: {best.modelName}")
    ensure_dir(os.path.dirname(os.path.abspath(output_path)))
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return errors
