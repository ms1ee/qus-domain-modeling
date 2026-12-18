"""Prediction error metrics, sensitivity analysis and latent-period comparison."""

from __future__ import annotations

import csv
import logging
import math
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS
from models.sir_model import SIRModel
from reporting import write_text_file

LOGGER = logging.getLogger(__name__)

CSV_FIELDS = [
    "model",
    "parameter",
    "base_value",
    "variation_percent",
    "parameter_value",
    "peak_infected",
    "peak_day",
    "final_size",
    "peak_change_percent",
    "final_size_change_percent",
]


def _paired(observed: object, predicted: object) -> Tuple[np.ndarray, np.ndarray]:
    """Return finite, aligned copies of observed and predicted arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        raise ValueError("no finite observed/predicted pairs available")
    return obs[mask], pred[mask]


def mean_squared_error(observed: object, predicted: object) -> float:
    """Mean squared error between observed and predicted series."""
    obs, pred = _paired(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def mean_absolute_error(observed: object, predicted: object) -> float:
    """Mean absolute error between observed and predicted series."""
    obs, pred = _paired(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


def evaluate_predictions(
    observed: object, predictions: Mapping[str, object]
) -> Dict[str, Dict[str, float]]:
    """Compute MSE and MAE for each named prediction series."""
    metrics: Dict[str, Dict[str, float]] = {}
    for name, pred in predictions.items():
        metrics[name] = {
            "mse": mean_squared_error(observed, pred),
            "mae": mean_absolute_error(observed, pred),
        }
        LOGGER.info("%s: MSE=%.4f MAE=%.4f", name, metrics[name]["mse"], metrics[name]["mae"])
    return metrics


def write_model_comparison(
    path: object,
    observed_label: str,
    metrics: Mapping[str, Mapping[str, float]],
    n_points: int,
    notes: Sequence[str] = (),
) -> str:
    """Write output/results/model_comparison.txt and return the best model name."""
    lines = [
        "Model prediction comparison",
        "=" * 60,
        f"Observed series: {observed_label}",
        f"Number of points: {n_points}",
        "",
        f"{'Model':<10}{'MSE':>22}{'MAE':>22}",
    ]
    for name, values in metrics.items():
        lines.append(f"{name:<10}{values['mse']:>22.4f}{values['mae']:>22.4f}")
    best = min(metrics, key=lambda k: metrics[k]["mse"]) if metrics else "none"
    lines += ["", f"Best model (lowest MSE): {best}"]
    lines += list(notes)
    write_text_file(path, lines)
    return best


def _summarize(infected: np.ndarray, susceptible: np.ndarray, population: float) -> Dict[str, float]:
    """Peak infectious count, its day and final epidemic size."""
    peak_idx = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_idx]),
        "peak_day": float(peak_idx),
        "final_size": float(population - susceptible[-1]),
    }


def run_and_summarize_sir(config: Mapping[str, object]) -> Dict[str, float]:
    """Run an SIR simulation and return summary outputs."""
    model = SIRModel(dict(config))
    result = model.run_simulation()
    return _summarize(result["I"], result["S"], model.N)


def run_and_summarize_seir(config: Mapping[str, object]) -> Dict[str, float]:
    """Run an SEIR simulation and return summary outputs including R0."""
    model = SEIRModel(dict(config))
    result = model.run_simulation()
    summary = _summarize(result["I"], result["S"], model.N)
    summary["R0_basic"] = float(result["R0_basic"])
    return summary


def _pct_change(value: float, base: float) -> float:
    """Percentage change relative to the baseline value."""
    if abs(base) < 1e-12:
        return float("nan")
    return 100.0 * (value - base) / abs(base)


def build_sensitivity_specs(sir_config: Mapping[str, object], seir_config: Mapping[str, object]) -> List[dict]:
    """Specifications for the sensitivity analysis of SIR and SEIR models."""
    return [
        {
            "model": "SIR",
            "base_config": {**SIR_DEFAULTS, **dict(sir_config)},
            "parameters": ["beta", "gamma"],
            "runner": run_and_summarize_sir,
        },
        {
            "model": "SEIR",
            "base_config": {**SEIR_DEFAULTS, **dict(seir_config)},
            "parameters": ["beta", "sigma", "gamma", "r"],
            "runner": run_and_summarize_seir,
        },
    ]


def run_sensitivity_analysis(specs: Sequence[dict], variations_percent: Sequence[float]) -> List[dict]:
    """One-at-a-time sensitivity analysis: vary each parameter by given percentages."""
    rows: List[dict] = []
    for spec in specs:
        base_cfg = dict(spec["base_config"])
        runner: Callable[[Mapping[str, object]], Dict[str, float]] = spec["runner"]
        base_out = runner(base_cfg)
        rows.append(_make_row(spec["model"], "baseline", float("nan"), 0.0, float("nan"), base_out, base_out))
        for param in spec["parameters"]:
            base_value = float(base_cfg[param])
            for variation in variations_percent:
                cfg = dict(base_cfg)
                value = base_value * (1.0 + variation / 100.0)
                cfg[param] = value
                try:
                    out = runner(cfg)
                except ValueError as exc:
                    LOGGER.warning("Sensitivity run skipped (%s %s %+g%%): %s",
                                   spec["model"], param, variation, exc)
                    continue
                rows.append(_make_row(spec["model"], param, base_value, variation, value, out, base_out))
    LOGGER.info("Sensitivity analysis produced %d rows", len(rows))
    return rows


def _make_row(model, parameter, base_value, variation, value, out, base_out) -> dict:
    """Assemble one CSV row with percentage changes relative to the baseline."""
    return {
        "model": model,
        "parameter": parameter,
        "base_value": base_value,
        "variation_percent": variation,
        "parameter_value": value,
        "peak_infected": out["peak_infected"],
        "peak_day": out["peak_day"],
        "final_size": out["final_size"],
        "peak_change_percent": _pct_change(out["peak_infected"], base_out["peak_infected"]),
        "final_size_change_percent": _pct_change(out["final_size"], base_out["final_size"]),
    }


def write_sensitivity_csv(rows: Sequence[dict], path: object) -> Path:
    """Write output/results/sensitivity_analysis.csv."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in CSV_FIELDS})
    LOGGER.info("Wrote sensitivity CSV %s", out)
    return out


def write_sensitivity_summary(rows: Sequence[dict], path: object) -> List[str]:
    """Rank parameters by elasticity of the final epidemic size; returns the text lines."""
    groups: Dict[Tuple[str, str], List[float]] = {}
    for row in rows:
        if row["parameter"] == "baseline":
            continue
        variation = float(row["variation_percent"])
        change = float(row["final_size_change_percent"])
        if variation == 0 or not math.isfinite(change):
            continue
        groups.setdefault((row["model"], row["parameter"]), []).append(change / variation)
    elasticities = {key: float(np.mean(vals)) for key, vals in groups.items()}
    ranking = sorted(elasticities.items(), key=lambda item: abs(item[1]), reverse=True)

    lines = [
        "Sensitivity analysis summary",
        "=" * 60,
        "Output metric: final epidemic size (cumulative infections).",
        "Elasticity = % change of output / % change of parameter (mean over variations).",
        "",
    ]
    if not ranking:
        lines.append("No valid sensitivity runs were available.")
    for rank, ((model, param), elasticity) in enumerate(ranking, start=1):
        lines.append(f"{rank}. {model}.{param}: elasticity = {elasticity:+.3f}")
    write_text_file(path, lines)
    return lines


def compare_latent_infectiousness(
    seir_config: Mapping[str, object], latent_values: Sequence[float]
) -> List[dict]:
    """Run SEIR with several latent-period infectiousness factors."""
    rows: List[dict] = []
    for value in latent_values:
        cfg = {**SEIR_DEFAULTS, **dict(seir_config), "latent_infectivity": float(value)}
        model = SEIRModel(cfg)
        result = model.run_simulation()
        summary = _summarize(result["I"], result["S"], model.N)
        rows.append({
            "latent_infectivity": float(value),
            "R0_basic": float(result["R0_basic"]),
            "peak_infected": summary["peak_infected"],
            "peak_day": summary["peak_day"],
            "final_size": summary["final_size"],
        })
    return rows


def write_latent_comparison(path: object, rows: Sequence[dict]) -> Path:
    """Write output/results/latent_period_comparison.txt."""
    lines = [
        "Latent-period infectiousness comparison (SEIR)",
        "=" * 60,
        "latent_infectivity = 0 means exposed individuals are not infectious (standard SEIR).",
        "",
        f"{'k':>6}{'R0':>12}{'peak I':>16}{'peak day':>12}{'final size':>16}",
    ]
    for row in rows:
        lines.append(
            f"{row['latent_infectivity']:>6.2f}{row['R0_basic']:>12.3f}"
            f"{row['peak_infected']:>16.1f}{row['peak_day']:>12.0f}{row['final_size']:>16.1f}"
        )
    baseline = next((r for r in rows if r["latent_infectivity"] == 0.0), None)
    if baseline is not None:
        lines.append("")
        for row in rows:
            if row is baseline:
                continue
            change = _pct_change(row["final_size"], baseline["final_size"])
            lines.append(
                f"With k = {row['latent_infectivity']:.2f}: final size changes by {change:+.2f}% "
                f"and peak infectious changes by "
                f"{_pct_change(row['peak_infected'], baseline['peak_infected']):+.2f}% "
                "relative to the non-infectious latent period."
            )
    return write_text_file(path, lines)
