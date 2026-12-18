"""Model evaluation: prediction errors, parameter sensitivity and latent-period comparison."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from config import SEIR_DEFAULTS, SIR_DEFAULTS, merge_config
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from parameter_estimation import EstimationResult
from reporting import write_lines


def _pair(observed, predicted) -> tuple[np.ndarray, np.ndarray]:
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same length")
    if obs.size == 0:
        raise ValueError("cannot evaluate errors on empty series")
    return obs, pred


def mean_squared_error(observed, predicted) -> float:
    """Mean squared error between observed and predicted series."""
    obs, pred = _pair(observed, predicted)
    return float(np.mean((pred - obs) ** 2))


def mean_absolute_error(observed, predicted) -> float:
    """Mean absolute error between observed and predicted series."""
    obs, pred = _pair(observed, predicted)
    return float(np.mean(np.abs(pred - obs)))


def compare_models(observed_i, observed_r,
                   estimates: Mapping[str, EstimationResult]) -> tuple[list[dict], str]:
    """Compare fitted models using MSE and MAE of the infectious and removed series.

    Returns the per-model metrics and a conclusion string naming the model with the
    smallest total MSE.
    """
    if not estimates:
        raise ValueError("no fitted models to compare")
    rows: list[dict] = []
    for name, estimate in estimates.items():
        pred_i = estimate.fitted_curves["I"]
        pred_r = estimate.fitted_curves["R"]
        mse_i = mean_squared_error(observed_i, pred_i)
        mae_i = mean_absolute_error(observed_i, pred_i)
        mse_r = mean_squared_error(observed_r, pred_r)
        mae_r = mean_absolute_error(observed_r, pred_r)
        rows.append({
            "model": name,
            "mse_I": mse_i, "mae_I": mae_i,
            "mse_R": mse_r, "mae_R": mae_r,
            "mse_total": (mse_i + mse_r) / 2.0,
            "mae_total": (mae_i + mae_r) / 2.0,
            "rmse_fit": estimate.rmse,
        })
    best = min(rows, key=lambda row: row["mse_total"])
    conclusion = (f"Best prediction accuracy (lowest total MSE): {best['model']} "
                  f"(MSE={best['mse_total']:.4g}, MAE={best['mae_total']:.4g}).")
    return rows, conclusion


def write_model_comparison(rows: Sequence[dict], conclusion: str, path: Path) -> Path:
    """Write the model comparison table and conclusion to a text file."""
    lines = ["Model comparison (in-sample prediction errors against Hubei data)", ""]
    lines.append(f"{'model':<8}{'MSE_I':>16}{'MAE_I':>16}{'MSE_R':>16}{'MAE_R':>16}"
                 f"{'MSE_total':>16}{'MAE_total':>16}")
    for row in rows:
        lines.append(f"{row['model']:<8}{row['mse_I']:>16.6g}{row['mae_I']:>16.6g}"
                     f"{row['mse_R']:>16.6g}{row['mae_R']:>16.6g}"
                     f"{row['mse_total']:>16.6g}{row['mae_total']:>16.6g}")
    lines.extend(["", "Conclusion:", conclusion])
    return write_lines(path, lines)


# ---------------------------------------------------------------------------
# Sensitivity analysis
# ---------------------------------------------------------------------------
def _sir_metrics(config: Mapping) -> dict:
    model = SIRModel(config)
    result = model.run_simulation()
    infectious = result["I"]
    peak_day = int(np.argmax(infectious))
    return {
        "R0": model.basic_reproduction_number(),
        "peak_infectious": float(infectious[peak_day]),
        "peak_day": peak_day,
        "final_recovered": float(result["R"][-1]),
        "final_susceptible": float(result["S"][-1]),
    }


def sensitivity_analysis(base_config: Mapping | None = None,
                         variations: Sequence[float] = (-0.2, -0.1, 0.1, 0.2),
                         parameters: Sequence[str] = ("beta", "gamma")) -> pd.DataFrame:
    """One-at-a-time sensitivity analysis of the SIR model.

    Each parameter is scaled by ``1 + v`` for every relative variation ``v``. The
    elasticity of the peak number of infectious individuals is computed as
    ``(relative change in peak) / v``.
    """
    base = merge_config(SIR_DEFAULTS, base_config)
    baseline = _sir_metrics(base)
    base_peak = baseline["peak_infectious"]
    rows: list[dict] = []
    for name in parameters:
        base_value = float(base[name])
        if base_value <= 0.0:
            raise ValueError(f"baseline value of {name} must be positive for sensitivity")
        for variation in (0.0,) + tuple(variations):
            cfg = dict(base)
            cfg[name] = base_value * (1.0 + variation)
            metrics = _sir_metrics(cfg)
            if base_peak > 0.0:
                rel_change = (metrics["peak_infectious"] - base_peak) / base_peak
            else:
                rel_change = math.nan
            elasticity = rel_change / variation if variation != 0.0 else math.nan
            rows.append({
                "parameter": name,
                "variation": variation,
                "parameter_value": cfg[name],
                "R0": metrics["R0"],
                "peak_infectious": metrics["peak_infectious"],
                "peak_day": metrics["peak_day"],
                "final_recovered": metrics["final_recovered"],
                "relative_change_peak": rel_change,
                "elasticity_peak": elasticity,
            })
    return pd.DataFrame(rows)


def write_sensitivity_outputs(df: pd.DataFrame, csv_path: Path, summary_path: Path) -> None:
    """Save the sensitivity table as CSV and a short ranking summary as text."""
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False)

    elasticities = df.dropna(subset=["elasticity_peak"]).groupby("parameter")[
        "elasticity_peak"].apply(lambda s: float(np.mean(np.abs(s))))
    lines = ["Sensitivity analysis summary (SIR model, peak infectious count)", ""]
    if elasticities.empty:
        lines.append("No outbreak was produced by the baseline; elasticities are undefined.")
    else:
        for name, value in elasticities.sort_values(ascending=False).items():
            lines.append(f"parameter {name}: mean |elasticity| of peak = {value:.4f}")
        most = elasticities.idxmax()
        lines.extend(["", f"Most influential parameter: {most}."])
    lines.append("Positive elasticity: increasing the parameter increases the peak.")
    write_lines(summary_path, lines)


# ---------------------------------------------------------------------------
# Latent-period infectiousness comparison
# ---------------------------------------------------------------------------
def latent_period_comparison(params: Mapping, factor: float = 0.5) -> list[dict]:
    """Compare SEIR dynamics without and with infectiousness during the latent period.

    ``params`` supplies N, beta, sigma, gamma, E0, I0, R0, days and dt (S0 may be None).
    ``factor`` is the relative infectiousness of exposed individuals in the second scenario.
    """
    rows: list[dict] = []
    scenarios = (("without_latent_infectiousness", 0.0),
                 ("with_latent_infectiousness", float(factor)))
    for label, eps in scenarios:
        cfg = merge_config(SEIR_DEFAULTS, params)
        cfg["latent_infectiousness"] = eps
        model = SEIRModel(cfg)
        result = model.run_simulation()
        infectious = result["I"]
        peak_day = int(np.argmax(infectious))
        rows.append({
            "scenario": label,
            "with_infectiousness": eps > 0.0,
            "latent_infectiousness": eps,
            "peak_infectious": float(infectious[peak_day]),
            "peak_day": peak_day,
            "final_recovered": float(result["R"][-1]),
            "R0_basic": result["R0_basic"],
        })
    return rows


def write_latent_comparison(rows: Sequence[dict], path: Path) -> Path:
    """Write the latent-period comparison table to a text file."""
    lines = ["Latent-period infectiousness comparison (SEIR model)", ""]
    lines.append(f"{'scenario':<32}{'eps':>8}{'peak_I':>16}{'peak_day':>10}"
                 f"{'final_R':>16}{'R0':>10}")
    for row in rows:
        lines.append(f"{row['scenario']:<32}{row['latent_infectiousness']:>8.3f}"
                     f"{row['peak_infectious']:>16.2f}{row['peak_day']:>10d}"
                     f"{row['final_recovered']:>16.2f}{row['R0_basic']:>10.4f}")
    if len(rows) >= 2:
        base, latent = rows[0], rows[1]
        diff = latent["peak_infectious"] - base["peak_infectious"]
        lines.extend(["", f"Peak infectious change when exposed individuals transmit: {diff:+.2f}."])
    return write_lines(path, lines)
