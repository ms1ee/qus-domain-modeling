"""Model evaluation: prediction errors, sensitivity analysis and latent-period study."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Tuple, Union

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.sir_model import SIRModel

LOGGER = logging.getLogger(__name__)


def peak_of(values, time) -> Tuple[float, float]:
    """Return (peak value, time of the peak)."""
    array = np.asarray(values, dtype=float)
    index = int(np.argmax(array))
    return float(array[index]), float(np.asarray(time, dtype=float)[index])


def prediction_errors(observed, predicted) -> Dict[str, float]:
    """Compute MSE, MAE and RMSE over finite observation/prediction pairs."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        raise ValueError("no finite observation/prediction pairs to compare")
    diff = pred[mask] - obs[mask]
    mse = float(np.mean(diff ** 2))
    return {
        "MSE": mse,
        "MAE": float(np.mean(np.abs(diff))),
        "RMSE": float(np.sqrt(mse)),
        "n": int(mask.sum()),
    }


def write_model_comparison(
    observed,
    predictions: Mapping[str, np.ndarray],
    path: Union[str, Path],
) -> Dict[str, Dict[str, float]]:
    """Compare models by prediction error and write results/model_comparison.txt."""
    metrics = {name: prediction_errors(observed, pred) for name, pred in predictions.items()}
    ranking = sorted(metrics, key=lambda name: metrics[name]["MSE"])
    lines = [
        "Model prediction comparison (cumulative confirmed cases, Hubei)",
        "",
        f"{'Model':<10}{'MSE':>20}{'MAE':>18}{'RMSE':>18}{'n':>6}",
    ]
    for name in ranking:
        m = metrics[name]
        lines.append(f"{name:<10}{m['MSE']:>20.2f}{m['MAE']:>18.2f}{m['RMSE']:>18.2f}{m['n']:>6d}")
    lines.append("")
    if ranking:
        lines.append(f"Best model by MSE: {ranking[0]}")
        lines.append(
            "Conclusion: models are ranked by MSE/MAE of predicted cumulative cases; "
            "smaller values indicate better agreement with the observed data."
        )
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return metrics


def _sir_outputs(config: Dict[str, object]) -> Dict[str, float]:
    """Key outputs of an SIR run used by the sensitivity analysis."""
    result = SIRModel(config).run_simulation()
    peak_i, peak_day = peak_of(result["I"], result["time"])
    return {"peak_infected": peak_i, "peak_day": peak_day,
            "final_recovered": float(result["R"][-1])}


def _seir_outputs(config: Dict[str, object]) -> Dict[str, float]:
    """Key outputs of an SEIR run used by the sensitivity analysis."""
    result = SEIRModel(config).run_simulation()
    peak_i, peak_day = peak_of(result["I"], result["time"])
    return {"peak_infected": peak_i, "peak_day": peak_day,
            "final_recovered": float(result["R"][-1])}


def run_sensitivity_analysis(
    sir_config: Dict[str, object],
    seir_config: Dict[str, object],
    relative_changes: Sequence[float],
    csv_path: Union[str, Path],
    summary_path: Union[str, Path],
) -> Tuple[pd.DataFrame, List[Dict[str, float]]]:
    """One-at-a-time sensitivity analysis of SIR and SEIR outputs.

    Each parameter is changed by the given relative amounts. The normalised
    sensitivity index is (dY/Y_base) / (dP/P_base), estimated from the lowest
    and highest relative change. Results are written to CSV and a summary file.
    """
    specs = [
        ("SIR", sir_config, ("beta", "gamma"), _sir_outputs),
        ("SEIR", seir_config, ("beta", "sigma", "gamma", "r"), _seir_outputs),
    ]
    rows = []
    indices = []
    low, high = min(relative_changes), max(relative_changes)
    for model_name, base_cfg, parameters, runner in specs:
        base_output = runner(dict(base_cfg))
        for parameter in parameters:
            base_value = float(base_cfg[parameter])
            outputs_by_change = {}
            for change in relative_changes:
                cfg = dict(base_cfg)
                cfg[parameter] = base_value * (1.0 + change)
                output = runner(cfg)
                outputs_by_change[change] = output
                rows.append({
                    "model": model_name,
                    "parameter": parameter,
                    "relative_change": change,
                    "parameter_value": cfg[parameter],
                    **output,
                })
            for metric in ("peak_infected", "final_recovered"):
                base_metric = base_output[metric]
                y_low = outputs_by_change[low][metric]
                y_high = outputs_by_change[high][metric]
                if base_metric == 0 or high == low:
                    index = float("nan")
                else:
                    index = ((y_high - y_low) / base_metric) / (high - low)
                indices.append({"model": model_name, "parameter": parameter,
                                "metric": metric, "sensitivity_index": index})

    frame = pd.DataFrame(rows)
    csv_file = Path(csv_path)
    csv_file.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(csv_file, index=False, float_format="%.6g")

    summary = ["Sensitivity analysis summary",
               "Normalised sensitivity index = (dY/Y_base)/(dP/P_base), "
               f"estimated over relative changes {low:+.0%} to {high:+.0%}.",
               "", f"{'model':<8}{'parameter':<12}{'metric':<18}{'index':>12}"]
    for entry in indices:
        summary.append(f"{entry['model']:<8}{entry['parameter']:<12}"
                       f"{entry['metric']:<18}{entry['sensitivity_index']:>12.4f}")
    ranked = sorted(
        (e for e in indices if e["metric"] == "final_recovered" and np.isfinite(e["sensitivity_index"])),
        key=lambda e: abs(e["sensitivity_index"]), reverse=True,
    )
    if ranked:
        summary.append("")
        summary.append("Most influential parameters (final recovered count):")
        for entry in ranked:
            summary.append(f"  {entry['model']} {entry['parameter']}: {entry['sensitivity_index']:.4f}")
    summary_file = Path(summary_path)
    summary_file.parent.mkdir(parents=True, exist_ok=True)
    summary_file.write_text("\n".join(summary) + "\n", encoding="utf-8")
    LOGGER.info("sensitivity analysis written to %s", csv_file)
    return frame, indices


def compare_latent_infectiousness(
    seir_config: Dict[str, object],
    epsilon: float,
    path: Union[str, Path],
) -> Dict[str, Dict[str, float]]:
    """Compare SEIR runs with and without infectiousness during incubation."""
    without_cfg = dict(seir_config, latent_infectiousness=0.0)
    with_cfg = dict(seir_config, latent_infectiousness=float(epsilon))
    summaries = {}
    for label, cfg in (("without_latent_infectiousness", without_cfg),
                       ("with_latent_infectiousness", with_cfg)):
        model = SEIRModel(cfg)
        result = model.run_simulation()
        peak_i, peak_day = peak_of(result["I"], result["time"])
        summaries[label] = {
            "epsilon": float(cfg["latent_infectiousness"]),
            "R0": float(result["R0_basic"]),
            "peak_infected": peak_i,
            "peak_day": peak_day,
            "final_recovered": float(result["R"][-1]),
            "total_infected": float(model.N - result["S"][-1]),
        }
    lines = ["Latent-period infectiousness comparison (SEIR model)", ""]
    for label, values in summaries.items():
        lines.append(label)
        for key, value in values.items():
            lines.append(f"  {key} = {value:.4f}")
        lines.append("")
    base = summaries["without_latent_infectiousness"]
    treated = summaries["with_latent_infectiousness"]
    lines.append(f"Peak infected difference (with - without) = "
                 f"{treated['peak_infected'] - base['peak_infected']:.4f}")
    lines.append(f"Total infected difference (with - without) = "
                 f"{treated['total_infected'] - base['total_infected']:.4f}")
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summaries
