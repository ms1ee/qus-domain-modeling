"""Model evaluation: prediction errors, parameter sensitivity and latent-period studies."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple, Union

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from parameter_estimation import simulate_seir, simulate_si, simulate_sir

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


def write_text(path: Union[str, Path], lines: Sequence[str]) -> Path:
    """Write lines of text to ``path``, creating parent directories."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def mse(observed: np.ndarray, predicted: np.ndarray) -> float:
    """Mean squared error over finite pairs."""
    o, p = np.asarray(observed, float), np.asarray(predicted, float)
    mask = np.isfinite(o) & np.isfinite(p)
    if not mask.any():
        return float("nan")
    return float(np.mean((o[mask] - p[mask]) ** 2))


def mae(observed: np.ndarray, predicted: np.ndarray) -> float:
    """Mean absolute error over finite pairs."""
    o, p = np.asarray(observed, float), np.asarray(predicted, float)
    mask = np.isfinite(o) & np.isfinite(p)
    if not mask.any():
        return float("nan")
    return float(np.mean(np.abs(o[mask] - p[mask])))


def predict_with_fit(model_name: str, fit: Mapping[str, Any], t: np.ndarray,
                     N: float, init: Mapping[str, float]) -> Dict[str, np.ndarray]:
    """Simulate a fitted model on the sample times ``t``."""
    p = fit["parameters"]
    if model_name == "SI":
        return {"I": simulate_si(t, p["beta_eff"], N, init["I0"])["I"]}
    if model_name == "SIR":
        sim = simulate_sir(t, p["beta"], p["gamma"], N, init["I0"], init["R0"])
        return {"I": sim["I"], "R": sim["R"]}
    if model_name == "SEIR":
        sim = simulate_seir(t, p["beta_eff"], p["sigma"], p["gamma"], N,
                            init["E0"], init["I0"], init["R0"])
        return {"E": sim["E"], "I": sim["I"], "R": sim["R"]}
    raise ValueError(f"unknown model {model_name!r}")


def compare_model_predictions(t: np.ndarray, observed: Mapping[str, np.ndarray], N: float,
                              fits: Mapping[str, Mapping[str, Any]],
                              init: Mapping[str, float],
                              output_path: Union[str, Path]) -> pd.DataFrame:
    """Compute MSE and MAE of each fitted model against observed series and write a report."""
    rows: List[Dict[str, Any]] = []
    for name, fit in fits.items():
        if not fit.get("success"):
            logger.warning("Skipping %s in model comparison: fit did not succeed", name)
            continue
        try:
            predictions = predict_with_fit(name, fit, t, N, init)
        except (RuntimeError, ValueError) as exc:
            logger.error("Prediction for %s failed: %s", name, exc)
            continue
        for series, predicted in predictions.items():
            if series not in observed:
                continue
            rows.append({"model": name, "series": series,
                         "MSE": mse(observed[series], predicted),
                         "MAE": mae(observed[series], predicted),
                         "RMSE": float(np.sqrt(mse(observed[series], predicted)))})
    df = pd.DataFrame(rows, columns=["model", "series", "MSE", "MAE", "RMSE"])

    lines = ["Model prediction error comparison", "=" * 40,
             "Errors are computed against the processed Hubei data (in-sample).", ""]
    if df.empty:
        lines.append("No model produced predictions.")
    else:
        lines.append(df.to_string(index=False, float_format=lambda v: f"{v:.6g}"))
        infectious = df[df["series"] == "I"]
        if not infectious.empty:
            best = infectious.sort_values("MSE").iloc[0]
            lines.append("")
            lines.append(f"Best model on I(t) by MSE: {best['model']} (MSE={best['MSE']:.6g})")
    write_text(output_path, lines)
    logger.info("Model comparison written to %s", output_path)
    return df


def _seir_metrics(config: Mapping[str, Any]) -> Dict[str, float]:
    """Run an SEIR configuration and return summary metrics."""
    model = SEIRModel(config)
    result = model.run_simulation()
    infectious = result["I"]
    population = model.N
    return {
        "R0": float(result["R0_basic"]),
        "peak_infected": float(infectious.max()),
        "peak_day": float(int(np.argmax(infectious))),
        "final_size_fraction": float(result["R"][-1] / population),
    }


def run_sensitivity_analysis(base_config: Mapping[str, Any], variation: float,
                             csv_path: Union[str, Path],
                             summary_path: Union[str, Path]) -> Tuple[pd.DataFrame, List[str]]:
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each of beta, sigma, gamma and r is decreased and increased by ``variation``
    (relative). Results go to a CSV file and an elasticity summary is written.
    """
    if not 0 < variation < 1:
        raise ValueError("variation must lie in (0, 1)")
    base_metrics = _seir_metrics(base_config)
    rows: List[Dict[str, Any]] = []
    elasticities: Dict[str, float] = {}
    for param in SENSITIVITY_PARAMETERS:
        base_value = float(base_config[param])
        peaks: Dict[str, float] = {}
        for label, factor in (("low", 1.0 - variation), ("base", 1.0), ("high", 1.0 + variation)):
            cfg = dict(base_config)
            cfg[param] = base_value * factor
            metrics = _seir_metrics(cfg)
            peaks[label] = metrics["peak_infected"]
            rows.append({"parameter": param, "case": label, "value": cfg[param], **metrics})
        base_peak = base_metrics["peak_infected"]
        if base_peak > 0:
            elasticities[param] = (peaks["high"] - peaks["low"]) / base_peak / (2 * variation)
        else:
            elasticities[param] = float("nan")

    df = pd.DataFrame(rows)
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False, float_format="%.6g")

    ranking = sorted(elasticities.items(), key=lambda item: -abs(np.nan_to_num(item[1])))
    lines = ["Sensitivity analysis summary (SEIR, one-at-a-time)", "=" * 50,
             f"Relative variation: +/-{variation:.0%}",
             f"Base R0 = {base_metrics['R0']:.4g}; base peak infected = "
             f"{base_metrics['peak_infected']:.4g} on day {base_metrics['peak_day']:.0f}",
             "", "Peak-infected elasticities (dimensionless):"]
    for param, value in ranking:
        lines.append(f"  {param}: {value:.4f}")
    lines.append("")
    lines.append("Most influential parameter: " + ranking[0][0])
    write_text(summary_path, lines)
    logger.info("Sensitivity analysis written to %s", csv_path)
    return df, lines


def run_latent_period_comparison(base_config: Mapping[str, Any], epsilons: Sequence[float],
                                 output_path: Union[str, Path]) -> pd.DataFrame:
    """Compare SEIR runs where exposed individuals are infectious with relative weight eps.

    The first value in ``epsilons`` (normally 0) is the baseline. Differences in the
    infectious curve against the baseline are reported.
    """
    if not epsilons:
        raise ValueError("epsilons must contain at least one value")
    runs = {}
    for eps in epsilons:
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = float(eps)
        runs[float(eps)] = SEIRModel(cfg).run_simulation()
    baseline_key = float(epsilons[0])
    baseline = runs[baseline_key]
    population = SEIRModel(base_config).N
    rows = []
    for eps, result in runs.items():
        infectious = result["I"]
        diff = np.abs(infectious - baseline["I"])
        rows.append({
            "latent_infectiousness": eps,
            "peak_infected": float(infectious.max()),
            "peak_day": int(np.argmax(infectious)),
            "final_size_fraction": float(result["R"][-1] / population),
            "total_ever_infected": float(population - result["S"][-1]),
            "max_abs_I_diff_vs_baseline": float(diff.max()),
            "mean_abs_I_diff_vs_baseline": float(diff.mean()),
        })
    df = pd.DataFrame(rows)
    lines = ["Latent-period infectiousness comparison (SEIR)", "=" * 50,
             f"Baseline: latent_infectiousness = {baseline_key}", "",
             df.to_string(index=False, float_format=lambda v: f"{v:.6g}")]
    write_text(output_path, lines)
    logger.info("Latent-period comparison written to %s", output_path)
    return df
