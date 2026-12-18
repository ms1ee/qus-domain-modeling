"""Sensitivity analysis, prediction error, model comparison and isolation/latent studies."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Sequence

import numpy as np
import pandas as pd

from models.isolation_seir_model import IsolationSEIRModel, baseline_without_isolation
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from parameter_estimation import ParameterEstimator, initial_conditions, simulate_model

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
MODELS_TO_COMPARE = ("SI", "SIR", "SEIR")


@dataclass
class PredictionError:
    """Mean squared error and mean absolute error of a prediction."""

    mse: float
    mae: float


def prediction_error(observed: Sequence[float], predicted: Sequence[float]) -> PredictionError:
    """Compute MSE and MAE between observed and predicted values."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted must be non-empty and of equal length")
    diff = obs - pred
    return PredictionError(mse=float(np.mean(diff ** 2)), mae=float(np.mean(np.abs(diff))))


def summarize_epidemic(infectious: np.ndarray, susceptible: np.ndarray, population: float) -> dict:
    """Peak infected, peak day and final epidemic size."""
    infectious = np.asarray(infectious, dtype=float)
    peak_index = int(np.argmax(infectious))
    return {
        "peak_infected": float(infectious[peak_index]),
        "peak_day": peak_index,
        "final_size": float(population - susceptible[-1]),
    }


# ----------------------------------------------------------------- sensitivity
def run_sensitivity(base_config=None, perturbations: Sequence[float] = (-0.2, -0.1, 0.1, 0.2)):
    """Perturb SEIR parameters one at a time and record epidemic metrics.

    Returns
    -------
    (pandas.DataFrame, dict)
        Table with one row per (parameter, perturbation) and a summary dict
        containing the mean absolute elasticity of the peak per parameter.
    """
    cfg = dict(SEIR_DEFAULTS)
    cfg.update(base_config or {})
    base_out = SEIRModel(cfg).run_simulation()
    base_metrics = summarize_epidemic(base_out["I"], base_out["S"], cfg["N"])
    base_peak = base_metrics["peak_infected"]

    rows = []
    for param in SENSITIVITY_PARAMETERS:
        for pct in [0.0] + [float(p) for p in perturbations if p != 0]:
            trial = dict(cfg)
            trial[param] = float(cfg[param]) * (1.0 + pct)
            out = SEIRModel(trial).run_simulation()
            metrics = summarize_epidemic(out["I"], out["S"], cfg["N"])
            peak_change = (metrics["peak_infected"] - base_peak) / base_peak * 100.0 if base_peak else float("nan")
            elasticity = (peak_change / 100.0) / pct if pct != 0 else float("nan")
            rows.append(
                {
                    "parameter": param,
                    "perturbation_percent": pct * 100.0,
                    "parameter_value": trial[param],
                    "peak_infected": metrics["peak_infected"],
                    "peak_day": metrics["peak_day"],
                    "final_size": metrics["final_size"],
                    "basic_reproduction_number": out["R0_basic"],
                    "peak_change_percent": peak_change,
                    "elasticity": elasticity,
                }
            )

    df = pd.DataFrame(rows)
    indices = {}
    for param in SENSITIVITY_PARAMETERS:
        values = df.loc[(df["parameter"] == param) & (df["perturbation_percent"] != 0), "elasticity"]
        indices[param] = float(np.nanmean(np.abs(values.to_numpy(dtype=float))))
    ranking = sorted(indices, key=lambda k: indices[k], reverse=True)
    summary = {
        "baseline": base_metrics,
        "baseline_R0": base_out["R0_basic"],
        "indices": indices,
        "ranking": ranking,
        "most_sensitive": ranking[0],
    }
    return df, summary


def write_sensitivity_files(df: pd.DataFrame, summary: dict, csv_path, txt_path) -> None:
    """Write the sensitivity table (CSV) and its textual summary."""
    csv_target = Path(csv_path)
    csv_target.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_target, index=False, float_format="%.6g")

    lines = [
        "Sensitivity analysis summary (SEIR model)",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        "Parameters perturbed one at a time by -20%, -10%, +10%, +20%.",
        "Index = mean |elasticity of peak infected| (dimensionless; higher = more sensitive).",
        "",
        f"Baseline peak infected: {summary['baseline']['peak_infected']:.2f} "
        f"on day {summary['baseline']['peak_day']}",
        f"Baseline final size: {summary['baseline']['final_size']:.2f}",
        f"Baseline basic reproduction number: {summary['baseline_R0']:.4f}",
        "",
    ]
    for param in summary["ranking"]:
        lines.append(f"  {param}: sensitivity index = {summary['indices'][param]:.4f}")
    lines.append("")
    lines.append(f"Most sensitive parameter: {summary['most_sensitive']}")
    Path(txt_path).parent.mkdir(parents=True, exist_ok=True)
    Path(txt_path).write_text("\n".join(lines) + "\n", encoding="utf-8")


# ------------------------------------------------------------ model comparison
def compare_models(observed: Dict[str, np.ndarray], N: int, estimator: ParameterEstimator, train_fraction: float = 0.8) -> dict:
    """Fit SI, SIR and SEIR on the first part of the data and predict the rest.

    Errors (MSE, MAE) are computed on the held-out test window for the active
    infectious series I, and for the removed series R where the model has it.
    """
    n_total = len(observed["I"])
    n_train = max(3, min(n_total - 1, int(round(n_total * train_fraction))))
    init_full = initial_conditions(observed, int(N))
    rows = []
    for name in MODELS_TO_COMPARE:
        fit = estimator.fit(name, observed, N, n_points=n_train)
        params = {k: v["fitted"] for k, v in fit["parameters"].items()}
        sim = simulate_model(name, params, int(N), init_full, n_total - 1)
        test = slice(n_train, n_total)

        err_i = prediction_error(observed["I"][test], sim["I"][test])
        row = {
            "model": name,
            "parameters": params,
            "n_train": n_train,
            "n_test": n_total - n_train,
            "mse_I": err_i.mse,
            "mae_I": err_i.mae,
            "mse_R": None,
            "mae_R": None,
        }
        if "R" in sim:
            err_r = prediction_error(observed["R"][test], sim["R"][test])
            row["mse_R"] = err_r.mse
            row["mae_R"] = err_r.mae
        rows.append(row)

    best = min(rows, key=lambda r: r["mse_I"])
    return {"rows": rows, "best_model": best["model"], "n_train": n_train, "n_total": n_total}


def write_model_comparison(comparison: dict, path) -> Path:
    """Write the prediction-accuracy table to a text file."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Model comparison: out-of-sample prediction accuracy",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        f"Training points: {comparison['n_train']} of {comparison['n_total']} days; "
        "models predict the remaining test days from day 0.",
        "",
        f"{'model':<6} {'MSE(I)':>16} {'MAE(I)':>14} {'MSE(R)':>16} {'MAE(R)':>14}",
    ]
    for row in comparison["rows"]:
        mse_r = "n/a" if row["mse_R"] is None else f"{row['mse_R']:.4f}"
        mae_r = "n/a" if row["mae_R"] is None else f"{row['mae_R']:.4f}"
        lines.append(
            f"{row['model']:<6} {row['mse_I']:>16.4f} {row['mae_I']:>14.4f} {mse_r:>16} {mae_r:>14}"
        )
    lines.append("")
    lines.append("Fitted parameters:")
    for row in comparison["rows"]:
        formatted = ", ".join(f"{k}={v:.6g}" for k, v in row["parameters"].items())
        lines.append(f"  {row['model']}: {formatted}")
    lines.append("")
    lines.append(f"Best model (lowest MSE on I): {comparison['best_model']}")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


# ------------------------------------------------------- latent infectiousness
def compare_latent_period(base_config=None, infectiousness_factor: float = 0.5) -> List[dict]:
    """Compare SEIR runs without and with infectiousness during the latent period.

    The second run lets exposed individuals transmit with relative
    infectiousness ``infectiousness_factor``. The effective reproduction number
    of that run is beta*r*(eps/sigma + 1/gamma).
    """
    cfg = dict(SEIR_DEFAULTS)
    cfg.update(base_config or {})
    rows = []
    for label, eps in ((False, 0.0), (True, float(infectiousness_factor))):
        trial = dict(cfg)
        trial["latent_infectiousness"] = eps
        model = SEIRModel(trial)
        out = model.run_simulation()
        metrics = summarize_epidemic(out["I"], out["S"], model.N)
        r0_eff = model.beta * model.r * (eps / model.sigma + 1.0 / model.gamma)
        rows.append(
            {
                "infectiousDuringLatent": label,
                "latent_infectiousness": eps,
                "peakInfected": int(round(metrics["peak_infected"])),
                "peakDay": metrics["peak_day"],
                "finalSize": int(round(metrics["final_size"])),
                "R0_effective": r0_eff,
            }
        )
    return rows


def write_latent_comparison(rows: List[dict], path) -> Path:
    """Write the latent-period comparison table to a text file."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Latent-period infectiousness comparison (SEIR)",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        "",
        f"{'infectious_in_latent':<22} {'factor':>7} {'peak_infected':>14} {'peak_day':>9} "
        f"{'final_size':>11} {'R0_eff':>8}",
    ]
    for row in rows:
        lines.append(
            f"{str(row['infectiousDuringLatent']):<22} {row['latent_infectiousness']:>7.2f} "
            f"{row['peakInfected']:>14d} {row['peakDay']:>9d} {row['finalSize']:>11d} "
            f"{row['R0_effective']:>8.3f}"
        )
    if len(rows) == 2:
        delta = rows[1]["peakInfected"] - rows[0]["peakInfected"]
        lines.append("")
        lines.append(f"Peak infected difference (with - without latent infectiousness): {delta:+d}")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


# ---------------------------------------------------------------- isolation
def _isolation_series(model: IsolationSEIRModel) -> dict:
    return {
        "time": model.time,
        "S": model.S,
        "E": model.E,
        "I": model.I,
        "Sq": model.Sq,
        "Eq": model.Eq,
        "H": model.H,
        "R": model.R,
    }


def compare_isolation(config: dict) -> dict:
    """Solve the isolation model with and without isolation measures."""
    iso = IsolationSEIRModel(config)
    iso.solve_ode()
    base = IsolationSEIRModel(baseline_without_isolation(config))
    base.solve_ode()

    iso_series = _isolation_series(iso)
    base_series = _isolation_series(base)
    metrics_iso = summarize_epidemic(iso.I, iso.S, iso.N)
    metrics_base = summarize_epidemic(base.I, base.S, base.N)
    reduction = 0.0
    if metrics_base["final_size"] > 0:
        reduction = (1.0 - metrics_iso["final_size"] / metrics_base["final_size"]) * 100.0
    peak_reduction = 0.0
    if metrics_base["peak_infected"] > 0:
        peak_reduction = (1.0 - metrics_iso["peak_infected"] / metrics_base["peak_infected"]) * 100.0
    return {
        "baseline": base_series,
        "isolation": iso_series,
        "metrics": {
            "baseline": metrics_base,
            "isolation": metrics_iso,
            "final_size_reduction_percent": reduction,
            "peak_reduction_percent": peak_reduction,
        },
    }


# ------------------------------------------------------------------ spatial
def summarize_spatial(result: dict, population: int) -> dict:
    """Peak infected, peak day and final size of a spatial simulation."""
    metrics = summarize_epidemic(result["I"], result["S"], population)
    metrics["max_isolated"] = int(np.max(result["isolated"]))
    return metrics


def spatial_inhibition(with_isolation: dict, without_isolation: dict) -> dict:
    """Relative reduction of peak and final size due to isolation."""
    peak_w = with_isolation["peak_infected"]
    peak_wo = without_isolation["peak_infected"]
    size_w = with_isolation["final_size"]
    size_wo = without_isolation["final_size"]
    peak_red = (1.0 - peak_w / peak_wo) * 100.0 if peak_wo > 0 else 0.0
    size_red = (1.0 - size_w / size_wo) * 100.0 if size_wo > 0 else 0.0
    return {"peak_reduction_percent": peak_red, "final_size_reduction_percent": size_red}
