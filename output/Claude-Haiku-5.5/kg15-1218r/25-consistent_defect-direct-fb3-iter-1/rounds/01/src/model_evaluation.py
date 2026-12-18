"""Model evaluation: prediction errors, consistency checks, sensitivity and latent-period studies."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "r", "sigma", "gamma")
COMPARTMENTS = ("S", "E", "I", "R", "Sq", "Eq", "H")


def mse(observed, predicted) -> float:
    """Mean squared error."""
    obs, pred = np.asarray(observed, float), np.asarray(predicted, float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted must have the same length")
    return float(np.mean((obs - pred) ** 2))


def mae(observed, predicted) -> float:
    """Mean absolute error."""
    obs, pred = np.asarray(observed, float), np.asarray(predicted, float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted must have the same length")
    return float(np.mean(np.abs(obs - pred)))


def write_lines(path, lines: Sequence[str]) -> None:
    """Write text lines to a file, creating parent folders."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def check_consistency(result: dict, N: float, tol: float = 1e-3) -> dict:
    """Check that compartments are finite, non-negative and sum to N."""
    keys = [k for k in COMPARTMENTS if k in result]
    arrays = [np.asarray(result[k], float) for k in keys]
    total = np.sum(arrays, axis=0)
    deviation = float(np.max(np.abs(total - N)) / N)
    finite = all(bool(np.all(np.isfinite(a))) for a in arrays)
    nonnegative = all(bool(np.all(a >= -1e-9)) for a in arrays)
    consistent = finite and nonnegative and deviation < tol
    if not consistent:
        logger.warning("Consistency check failed (deviation=%.3e)", deviation)
    return {"max_relative_deviation": deviation, "finite": finite,
            "non_negative": nonnegative, "consistent": consistent}


def summarize_epidemic(result: dict, N: float) -> Dict[str, float]:
    """Peak infection, peak day, final size and total infected from an SEIR-type result."""
    I = np.asarray(result["I"], float)
    peak_idx = int(np.argmax(I))
    return {
        "peak_infected": float(I[peak_idx]),
        "peak_day": float(peak_idx),
        "final_size_R": float(result["R"][-1]),
        "total_infected": float(N - result["S"][-1]),
        "R0_basic": float(result.get("R0_basic", float("nan"))),
    }


def compare_predictions(observed_I, predictions: Dict[str, np.ndarray], path) -> dict:
    """Compute MSE and MAE for each prediction series and rank the models by MSE."""
    scores = {}
    for name, pred in predictions.items():
        scores[name] = {"mse": mse(observed_I, pred), "mae": mae(observed_I, pred)}
    ranking = sorted(scores, key=lambda n: scores[n]["mse"])
    lines = ["Model prediction accuracy (active infectious cases I)", "=" * 50]
    for name in ranking:
        lines.append(f"{name}: MSE = {scores[name]['mse']:.4f}, MAE = {scores[name]['mae']:.4f}")
    lines.append("")
    lines.append(f"Best model by MSE: {ranking[0]}")
    lines.append("Conclusion: the model with the smallest MSE/MAE fits the real data best.")
    write_lines(path, lines)
    return {"scores": scores, "best": ranking[0]}


def latent_period_comparison(base_config: dict, path) -> dict:
    """Compare SEIR with (E_infectivity=1) and without (0) infectiousness in the incubation period."""
    results = {}
    for label, weight in (("without_latent_infectiousness", 0.0),
                          ("with_latent_infectiousness", 1.0)):
        cfg = {**base_config, "E_infectivity": weight}
        model = SEIRModel(cfg)
        res = model.run_simulation()
        results[label] = summarize_epidemic(res, model.N)
        results[label]["consistency"] = check_consistency(res, model.N)["consistent"]
    lines = ["Latent-period infectiousness comparison (SEIR)", "=" * 50]
    for label, summary in results.items():
        lines.append(label)
        for key, value in summary.items():
            lines.append(f"  {key}: {value}")
    base = results["without_latent_infectiousness"]["total_infected"]
    other = results["with_latent_infectiousness"]["total_infected"]
    if base > 0:
        lines.append(f"Relative increase in total infected: {(other - base) / base * 100:.2f}%")
    write_lines(path, lines)
    return results


def sensitivity_analysis(base_config: dict, csv_path, summary_path,
                         perturbation: float = 0.2) -> Tuple[pd.DataFrame, Dict[str, float]]:
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is decreased and increased by ``perturbation``. Returns the results
    table and the elasticity of peak infection with respect to each parameter.
    """
    base_model = SEIRModel(base_config)
    base_res = summarize_epidemic(base_model.run_simulation(), base_model.N)
    rows = [{"parameter": "baseline", "perturbation": 0.0,
             "value": float("nan"), **base_res}]
    elasticity: Dict[str, float] = {}
    for param in SENSITIVITY_PARAMETERS:
        base_val = float(base_config[param])
        outputs = {}
        for label, factor in ((f"-{int(perturbation * 100)}%", 1 - perturbation),
                              (f"+{int(perturbation * 100)}%", 1 + perturbation)):
            value = base_val * factor
            model = SEIRModel({**base_config, param: value})
            summary = summarize_epidemic(model.run_simulation(), model.N)
            outputs[label] = summary
            rows.append({"parameter": param, "perturbation": label, "value": value, **summary})
        lo, hi = outputs[f"-{int(perturbation * 100)}%"], outputs[f"+{int(perturbation * 100)}%"]
        denom_p = 2 * perturbation
        y_base = base_res["peak_infected"]
        if base_val != 0 and y_base != 0:
            elasticity[param] = ((hi["peak_infected"] - lo["peak_infected"]) / y_base) / denom_p
        else:
            elasticity[param] = float("nan")

    df = pd.DataFrame(rows)
    csv_target = Path(csv_path)
    csv_target.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_target, index=False, encoding="utf-8-sig")

    lines = ["Sensitivity analysis summary (SEIR, +/-20% one-at-a-time)", "=" * 55,
             f"Baseline peak infected: {base_res['peak_infected']:.2f} on day "
             f"{base_res['peak_day']:.0f}",
             "Elasticity of peak infection with respect to each parameter:"]
    for param, value in sorted(elasticity.items(), key=lambda kv: -abs(kv[1])
                               if np.isfinite(kv[1]) else 0):
        lines.append(f"  {param}: {value:.4f}")
    if elasticity:
        finite = {k: v for k, v in elasticity.items() if np.isfinite(v)}
        if finite:
            most = max(finite, key=lambda k: abs(finite[k]))
            lines.append(f"Most influential parameter: {most}")
    write_lines(summary_path, lines)
    return df, elasticity
