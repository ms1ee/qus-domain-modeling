"""Prediction error metrics, parameter sensitivity and latent-period comparison."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Tuple

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from reporting import write_lines


def mean_squared_error(observed: Sequence[float], predicted: Sequence[float]) -> float:
    """Return the mean squared error between two equal-length sequences."""
    o = np.asarray(observed, dtype=float)
    p = np.asarray(predicted, dtype=float)
    if o.shape != p.shape or o.size == 0:
        raise ValueError("observed and predicted must be non-empty and of equal length")
    return float(np.mean((o - p) ** 2))


def mean_absolute_error(observed: Sequence[float], predicted: Sequence[float]) -> float:
    """Return the mean absolute error between two equal-length sequences."""
    o = np.asarray(observed, dtype=float)
    p = np.asarray(predicted, dtype=float)
    if o.shape != p.shape or o.size == 0:
        raise ValueError("observed and predicted must be non-empty and of equal length")
    return float(np.mean(np.abs(o - p)))


def compare_predictions(observed: Sequence[float], predictions: Mapping[str, np.ndarray],
                        path) -> Dict[str, Dict[str, float]]:
    """Compute MSE and MAE for each model prediction and write the comparison file."""
    obs = np.asarray(observed, dtype=float)
    metrics: Dict[str, Dict[str, float]] = {}
    for name, pred in predictions.items():
        pred_arr = np.asarray(pred, dtype=float)
        n = min(len(obs), len(pred_arr))
        metrics[name] = {
            "MSE": mean_squared_error(obs[:n], pred_arr[:n]),
            "MAE": mean_absolute_error(obs[:n], pred_arr[:n]),
        }
    finite = {k: v for k, v in metrics.items() if np.isfinite(v["MSE"])}
    best = min(finite, key=lambda k: finite[k]["MSE"]) if finite else None
    lines = ["Model prediction accuracy comparison",
             "Observed series: daily active infections I (Hubei data)",
             "=" * 60,
             f"{'model':<28}{'MSE':>18}{'MAE':>18}"]
    for name, vals in metrics.items():
        lines.append(f"{name:<28}{vals['MSE']:>18.4f}{vals['MAE']:>18.4f}")
    lines.append("")
    lines.append(f"Best model by MSE: {best if best else 'not available'}")
    write_lines(path, lines)
    return metrics


def seir_metrics(config: Mapping) -> Dict[str, float]:
    """Run an SEIR simulation and return peak infection, peak day and final size."""
    model = SEIRModel(dict(config))
    result = model.run_simulation()
    infected = result["I"]
    idx = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[idx]),
        "peak_day": int(result["time"][idx]),
        "final_size": float(result["R"][-1] / model.N),
        "R0_basic": float(result["R0_basic"]),
    }


def run_sensitivity_analysis(base_config: Mapping, csv_path, summary_path,
                             perturbations: Sequence[float] = (-0.2, -0.1, 0.1, 0.2),
                             parameters: Sequence[str] = ("beta", "sigma", "gamma", "r"),
                             elasticity_step: float = 0.1) -> pd.DataFrame:
    """Vary each parameter by the given relative perturbations and record SEIR outputs."""
    base = dict(base_config)
    rows: List[Dict[str, object]] = []
    baseline = seir_metrics(base)
    rows.append({"parameter": "baseline", "perturbation": 0.0,
                 "value": float("nan"), **baseline})
    for name in parameters:
        base_value = float(base[name])
        for pert in perturbations:
            cfg = dict(base)
            cfg[name] = base_value * (1.0 + pert)
            rows.append({"parameter": name, "perturbation": pert,
                         "value": cfg[name], **seir_metrics(cfg)})
    frame = pd.DataFrame(rows)
    Path(csv_path).parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(csv_path, index=False)

    lines = ["Sensitivity analysis summary (SEIR model)",
             f"Baseline peak infected: {baseline['peak_infected']:.2f} "
             f"on day {baseline['peak_day']}",
             f"Baseline final epidemic size: {baseline['final_size']:.4f}",
             f"Elasticity step: +/-{elasticity_step:.0%}",
             "Elasticity = (relative change in peak infected) / (relative change in parameter)",
             ""]
    elasticities: List[Tuple[str, float]] = []
    base_peak = baseline["peak_infected"]
    for name in parameters:
        up = seir_metrics({**base, name: float(base[name]) * (1.0 + elasticity_step)})
        down = seir_metrics({**base, name: float(base[name]) * (1.0 - elasticity_step)})
        if base_peak > 0:
            elasticity = (up["peak_infected"] - down["peak_infected"]) / (2 * elasticity_step * base_peak)
        else:
            elasticity = float("nan")
        elasticities.append((name, elasticity))
        lines.append(f"{name}: peak-infected elasticity = {elasticity:.4f}")
    ranked = sorted((e for e in elasticities if np.isfinite(e[1])),
                    key=lambda item: abs(item[1]), reverse=True)
    lines.append("")
    if ranked:
        lines.append("Parameters ranked by influence on peak infections: " +
                     ", ".join(name for name, _ in ranked))
    write_lines(summary_path, lines)
    return frame


def run_latent_period_comparison(base_config: Mapping, path) -> List[Dict[str, object]]:
    """Compare SEIR outputs with and without infectiousness during the incubation period."""
    scenarios = [("with_latent_infectiousness", 1.0), ("without_latent_infectiousness", 0.0)]
    results: List[Dict[str, object]] = []
    lines = ["Latent-period infectiousness comparison (SEIR model)", "=" * 64,
             f"{'scenario':<34}{'infectious_in_E':>16}{'peak_infected':>16}"
             f"{'peak_day':>10}{'final_size':>13}"]
    for label, rho in scenarios:
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = rho
        metrics = seir_metrics(cfg)
        results.append({
            "scenario": label,
            "withInfectiousness": rho > 0,
            "peakInfected": metrics["peak_infected"],
            "peakDay": metrics["peak_day"],
            "finalSize": metrics["final_size"],
            "filePath": str(path),
        })
        lines.append(f"{label:<34}{str(rho > 0):>16}{metrics['peak_infected']:>16.2f}"
                     f"{metrics['peak_day']:>10d}{metrics['final_size']:>13.4f}")
    if len(results) == 2:
        diff = results[0]["peakInfected"] - results[1]["peakInfected"]
        lines.append("")
        lines.append(f"Peak infected difference (with - without): {diff:.2f}")
    write_lines(path, lines)
    return results
