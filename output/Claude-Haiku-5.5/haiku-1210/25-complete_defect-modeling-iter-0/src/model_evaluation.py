"""Model evaluation, sensitivity analysis and latent-period comparison."""

import math
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Mapping, Sequence

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from report import ensure_parent_dir, write_lines


@dataclass
class ModelEvaluation:
    """Prediction error metrics of one model against observations."""

    model_name: str
    mean_squared_error: float
    mean_absolute_error: float
    per_variable_mse: Dict[str, float] = field(default_factory=dict)
    per_variable_mae: Dict[str, float] = field(default_factory=dict)


def mean_squared_error(observed: Sequence[float], predicted: Sequence[float]) -> float:
    """Mean squared error between two equally long sequences."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same shape")
    return float(np.mean((obs - pred) ** 2))


def mean_absolute_error(observed: Sequence[float], predicted: Sequence[float]) -> float:
    """Mean absolute error between two equally long sequences."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same shape")
    return float(np.mean(np.abs(obs - pred)))


def evaluate_model(model_name: str, observed: Mapping[str, Sequence[float]],
                   predicted: Mapping[str, Sequence[float]]) -> ModelEvaluation:
    """Compute MSE and MAE over all variables present in both mappings."""
    keys = [key for key in observed if key in predicted]
    if not keys:
        raise ValueError("no common variables between observed and predicted data")
    per_mse = {}
    per_mae = {}
    obs_all = []
    pred_all = []
    for key in keys:
        obs = np.asarray(observed[key], dtype=float)
        pred = np.asarray(predicted[key], dtype=float)
        per_mse[key] = mean_squared_error(obs, pred)
        per_mae[key] = mean_absolute_error(obs, pred)
        obs_all.append(obs)
        pred_all.append(pred)
    obs_stack = np.concatenate(obs_all)
    pred_stack = np.concatenate(pred_all)
    return ModelEvaluation(
        model_name=model_name,
        mean_squared_error=mean_squared_error(obs_stack, pred_stack),
        mean_absolute_error=mean_absolute_error(obs_stack, pred_stack),
        per_variable_mse=per_mse,
        per_variable_mae=per_mae,
    )


def write_model_comparison(path, evaluations: Sequence[ModelEvaluation], notes: Sequence[str]):
    """Write the model prediction accuracy comparison."""
    lines = [
        "Model prediction accuracy comparison",
        "Generated: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "",
        f"{'model':<10}{'MSE':>18}{'MAE':>18}",
    ]
    for ev in evaluations:
        lines.append(f"{ev.model_name:<10}{ev.mean_squared_error:>18.4f}"
                     f"{ev.mean_absolute_error:>18.4f}")
        for key in ev.per_variable_mse:
            lines.append(f"    {key}: MSE={ev.per_variable_mse[key]:.4f} "
                         f"MAE={ev.per_variable_mae[key]:.4f}")
    if evaluations:
        best = min(evaluations, key=lambda ev: ev.mean_squared_error)
        lines.append("")
        lines.append(f"Most accurate model (lowest MSE): {best.model_name}")
    lines.append("")
    lines.extend(notes)
    return write_lines(path, lines)


def summarize_epidemic(result: Mapping, population: float) -> Dict[str, float]:
    """Peak, final size and attack rate of a simulated epidemic."""
    infectious = np.asarray(result["I"], dtype=float)
    susceptible = np.asarray(result["S"], dtype=float)
    peak_index = int(np.argmax(infectious))
    recovered = np.asarray(result.get("R", np.zeros_like(susceptible)), dtype=float)
    return {
        "peak_infectious": float(infectious[peak_index]),
        "peak_day": peak_index,
        "final_recovered": float(recovered[-1]),
        "final_susceptible": float(susceptible[-1]),
        "attack_rate": float((float(population) - susceptible[-1]) / float(population)),
    }


def _run_model(model_name: str, config: Mapping):
    """Run SIR or SEIR with the given configuration."""
    if model_name == "SIR":
        return SIRModel(dict(config)).run_simulation()
    return SEIRModel(dict(config)).run_simulation()


def _safe_ratio(numerator: float, denominator: float) -> float:
    if denominator == 0 or not math.isfinite(denominator):
        return float("nan")
    return numerator / denominator


def run_sensitivity_analysis(sir_config: Mapping, seir_config: Mapping,
                             perturbation: float = 0.1) -> pd.DataFrame:
    """Vary each main parameter by +/- perturbation and record output changes.

    Output metrics: peak infectious count, peak day and final epidemic size.
    The sensitivity index is the relative output change divided by the
    relative parameter change for each perturbed case.
    """
    if not 0.0 < perturbation < 1.0:
        raise ValueError("perturbation must lie strictly between 0 and 1")
    parameter_sets = {"SIR": (sir_config, ("beta", "gamma")),
                      "SEIR": (seir_config, ("beta", "sigma", "gamma"))}
    rows = []
    for model_name, (base_config, names) in parameter_sets.items():
        base_summary = _summary_outputs(_run_model(model_name, base_config))
        for name in names:
            base_value = float(base_config[name])
            for case, factor in (("minus", 1.0 - perturbation), ("base", 1.0),
                                 ("plus", 1.0 + perturbation)):
                config = dict(base_config)
                config[name] = base_value * factor
                summary = _summary_outputs(_run_model(model_name, config))
                rel_param = _safe_ratio(config[name] - base_value, base_value)
                sensitivity_peak = _safe_ratio(
                    _safe_ratio(summary["peak_infectious"] - base_summary["peak_infectious"],
                                base_summary["peak_infectious"]), rel_param)
                sensitivity_final = _safe_ratio(
                    _safe_ratio(summary["final_size"] - base_summary["final_size"],
                                base_summary["final_size"]), rel_param)
                rows.append({
                    "model": model_name,
                    "parameter": name,
                    "case": case,
                    "value": config[name],
                    "peak_infectious": summary["peak_infectious"],
                    "peak_day": summary["peak_day"],
                    "final_size": summary["final_size"],
                    "sensitivity_peak": sensitivity_peak,
                    "sensitivity_final": sensitivity_final,
                })
    return pd.DataFrame(rows)


def _summary_outputs(result: Mapping) -> Dict[str, float]:
    infectious = np.asarray(result["I"], dtype=float)
    recovered = np.asarray(result["R"], dtype=float)
    peak_index = int(np.argmax(infectious))
    return {
        "peak_infectious": float(infectious[peak_index]),
        "peak_day": peak_index,
        "final_size": float(recovered[-1]),
    }


def write_sensitivity_outputs(frame: pd.DataFrame, csv_path, summary_path):
    """Write the sensitivity CSV table and a plain-text ranking summary."""
    ensure_parent_dir(csv_path)
    frame.to_csv(csv_path, index=False, float_format="%.6g")
    lines = [
        "Sensitivity analysis summary",
        "Generated: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "Sensitivity index = (relative output change) / (relative parameter change).",
        "",
    ]
    for model_name in frame["model"].unique():
        subset = frame[(frame["model"] == model_name) & (frame["case"] == "plus")]
        lines.append(f"Model {model_name}:")
        ranked = subset.assign(abs_index=subset["sensitivity_final"].abs()) \
            .sort_values("abs_index", ascending=False)
        for _, row in ranked.iterrows():
            lines.append(f"  {row['parameter']}: final-size index = "
                         f"{row['sensitivity_final']:.4f}, peak index = "
                         f"{row['sensitivity_peak']:.4f}")
        lines.append("")
    write_lines(summary_path, lines)
    return csv_path, summary_path


def compare_latent_infectiousness(seir_config: Mapping) -> List[Dict[str, object]]:
    """Compare SEIR outcomes with and without infectiousness in the latent period.

    Two scenarios are used: the PRD baseline transmission rate and a
    supercritical rate (beta = 0.3) where the epidemic actually takes off.
    """
    scenarios = {"PRD baseline": float(seir_config["beta"]), "supercritical": 0.3}
    rows = []
    for label, beta in scenarios.items():
        for flag in (False, True):
            config = dict(seir_config)
            config["beta"] = beta
            config["infectious_during_latent"] = flag
            model = SEIRModel(config)
            result = model.run_simulation()
            summary = summarize_epidemic(result, model.N)
            rows.append({
                "scenario": label,
                "beta": beta,
                "latent_infectious": flag,
                "R0_basic": result["R0_basic"],
                **summary,
            })
    return rows


def write_latent_comparison(path, rows: Sequence[Mapping]):
    """Write the latent-period infectiousness comparison table."""
    lines = [
        "Latent-period infectiousness comparison (SEIR)",
        "Generated: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "",
        f"{'scenario':<16}{'beta':>8}{'latent_inf':>12}{'R0':>8}"
        f"{'peak_I':>14}{'peak_day':>10}{'final_R':>14}{'attack_rate':>14}",
    ]
    for row in rows:
        lines.append(
            f"{row['scenario']:<16}{row['beta']:>8.3f}{str(row['latent_infectious']):>12}"
            f"{row['R0_basic']:>8.3f}{row['peak_infectious']:>14.2f}"
            f"{row['peak_day']:>10d}{row['final_recovered']:>14.2f}"
            f"{row['attack_rate']:>14.4f}")
    lines.append("")
    lines.append("Infectiousness of exposed people raises the effective transmission "
                 "pressure; compare the rows with latent_inf True and False.")
    return write_lines(path, lines)
