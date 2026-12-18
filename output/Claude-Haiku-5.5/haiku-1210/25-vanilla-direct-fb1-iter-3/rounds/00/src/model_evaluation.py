"""Model evaluation: sensitivity analysis, prediction accuracy, latent-period
comparison and spatial isolation strategy analysis."""

from __future__ import annotations

import copy
import logging
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

import config as project_config
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger(__name__)

SPATIAL_ISOLATION_STRATEGIES: Dict[str, Tuple[float, float]] = {
    "no_isolation": (0.0, 0.0),
    "exposed_isolation_only": (1.0 / 5.0, 0.0),
    "infectious_isolation_only": (0.0, 1.0 / 3.0),
    "combined_isolation": (1.0 / 5.0, 1.0 / 3.0),
}


def _peak(series: np.ndarray) -> Tuple[float, int]:
    idx = int(np.argmax(series))
    return float(series[idx]), idx


def _pct(new: float, old: float) -> float:
    if old is None or new is None or abs(old) < 1e-12:
        return float("nan")
    return (new - old) / old * 100.0


# ---------------------------------------------------------------------------
# Output summaries
# ---------------------------------------------------------------------------
def _sir_outputs(config: Dict[str, Any]) -> Dict[str, float]:
    model = SIRModel(config)
    result = model.run_simulation()
    peak_i, peak_day = _peak(result["I"])
    return {"peak_I": peak_i, "peak_day": float(peak_day),
            "final_size": float(result["R"][-1]),
            "R0": float(model.basic_reproduction_number())}


def _seir_outputs(config: Dict[str, Any]) -> Dict[str, float]:
    model = SEIRModel(config)
    result = model.run_simulation()
    peak_i, peak_day = _peak(result["I"])
    peak_e, _ = _peak(result["E"])
    return {"peak_I": peak_i, "peak_day": float(peak_day), "peak_E": peak_e,
            "final_size": float(result["R"][-1]), "R0": result["R0_basic"]}


# ---------------------------------------------------------------------------
# Sensitivity analysis
# ---------------------------------------------------------------------------
def _elasticity(minus: Optional[Dict[str, float]], plus: Optional[Dict[str, float]],
                base: Dict[str, float], key: str, perturbation: float) -> float:
    """Elasticity (dY/Y) / (dX/X) estimated by a central difference."""
    if minus is None or plus is None or perturbation == 0 or abs(base[key]) < 1e-12:
        return float("nan")
    return (plus[key] - minus[key]) / (2.0 * perturbation * base[key])


def run_sensitivity_analysis(sir_config: Optional[Dict[str, Any]] = None,
                             seir_config: Optional[Dict[str, Any]] = None,
                             perturbation: Optional[float] = None) -> pd.DataFrame:
    """Perturb each parameter by +/- perturbation and record output changes."""
    if perturbation is None:
        perturbation = project_config.DEFAULT_CONFIG["estimation"]["sensitivity_perturbation"]
    sir_base = project_config.resolve_config("sir", sir_config)
    seir_base = project_config.resolve_config("seir", seir_config)
    specs = [
        ("SIR", sir_base, ("beta", "gamma"), _sir_outputs),
        ("SEIR", seir_base, ("beta", "sigma", "gamma", "r"), _seir_outputs),
    ]
    rows: List[Dict[str, Any]] = []
    for model_name, base, names, runner in specs:
        base_out = runner(base)
        for name in names:
            base_value = float(base[name])
            outs: Dict[str, Tuple[float, Dict[str, Any], Optional[Dict[str, float]]]] = {}
            for label, factor in (("minus", 1.0 - perturbation), ("plus", 1.0 + perturbation)):
                cfg = copy.deepcopy(base)
                cfg[name] = base_value * factor
                try:
                    outs[label] = (factor, cfg, runner(cfg))
                except ValueError as exc:
                    logger.warning("sensitivity run skipped (%s %s): %s", model_name, name, exc)
                    outs[label] = (factor, cfg, None)
            m_out, p_out = outs["minus"][2], outs["plus"][2]
            el_final = _elasticity(m_out, p_out, base_out, "final_size", perturbation)
            el_peak = _elasticity(m_out, p_out, base_out, "peak_I", perturbation)
            for label in ("minus", "plus"):
                factor, cfg, out = outs[label]
                if out is None:
                    continue
                rows.append({
                    "model": model_name,
                    "parameter": name,
                    "perturbation": label,
                    "value": cfg[name],
                    "change_pct": (factor - 1.0) * 100.0,
                    "peak_I": out["peak_I"],
                    "peak_day": out["peak_day"],
                    "final_size": out["final_size"],
                    "R0": out["R0"],
                    "delta_peak_I_pct": _pct(out["peak_I"], base_out["peak_I"]),
                    "delta_final_size_pct": _pct(out["final_size"], base_out["final_size"]),
                    "elasticity_final_size": el_final,
                    "elasticity_peak_I": el_peak,
                })
    return pd.DataFrame(rows)


def write_sensitivity_outputs(df: pd.DataFrame, csv_path, summary_path) -> List[str]:
    """Write the sensitivity CSV and a text summary; returns the summary lines."""
    csv_path, summary_path = Path(csv_path), Path(summary_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False, float_format="%.6g")
    lines = ["Sensitivity analysis summary", "=" * 28,
             f"Rows written: {len(df)} (see {csv_path.name})", ""]
    if df.empty:
        lines.append("No valid sensitivity runs.")
    else:
        for model_name, sub in df.groupby("model"):
            elas = sub.groupby("parameter")["elasticity_final_size"].first().dropna()
            if elas.empty:
                lines.append(f"{model_name}: no valid elasticity values")
                continue
            ranked = elas.abs().sort_values(ascending=False)
            lines.append(f"{model_name}: most influential parameter on final epidemic size "
                         f"is '{ranked.index[0]}' (|elasticity| = {ranked.iloc[0]:.4f})")
            for name, value in ranked.items():
                lines.append(f"  {name}: |elasticity of final size| = {value:.4f}")
            lines.append("")
    summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lines


# ---------------------------------------------------------------------------
# Prediction accuracy
# ---------------------------------------------------------------------------
def compare_model_predictions(data: Dict[str, np.ndarray], sir_fit: Dict[str, Any],
                              seir_fit: Optional[Dict[str, Any]]) -> pd.DataFrame:
    """Compare MSE and MAE of fitted models and a naive persistence baseline."""
    I_obs = np.asarray(data["I"], dtype=float)
    R_obs = np.asarray(data["R"], dtype=float)
    predictions: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}
    if sir_fit and sir_fit.get("simulated"):
        predictions["SIR (fitted)"] = (sir_fit["simulated"]["I"], sir_fit["simulated"]["R"])
    if seir_fit and seir_fit.get("simulated"):
        predictions["SEIR (fitted)"] = (seir_fit["simulated"]["I"], seir_fit["simulated"]["R"])
    prev_I = np.concatenate([[I_obs[0]], I_obs[:-1]])
    prev_R = np.concatenate([[R_obs[0]], R_obs[:-1]])
    predictions["Naive persistence baseline"] = (prev_I, prev_R)

    rows = []
    for name, (pred_I, pred_R) in predictions.items():
        err_i = np.asarray(pred_I, dtype=float) - I_obs
        err_r = np.asarray(pred_R, dtype=float) - R_obs
        mse_i, mse_r = float(np.mean(err_i ** 2)), float(np.mean(err_r ** 2))
        mae_i, mae_r = float(np.mean(np.abs(err_i))), float(np.mean(np.abs(err_r)))
        rows.append({
            "model": name,
            "MSE_I": mse_i, "MAE_I": mae_i,
            "MSE_R": mse_r, "MAE_R": mae_r,
            "MSE_total": (mse_i + mse_r) / 2.0,
            "MAE_total": (mae_i + mae_r) / 2.0,
        })
    return pd.DataFrame(rows)


def write_model_comparison(df: pd.DataFrame, path) -> str:
    """Write the model comparison table and conclusion; returns the conclusion text."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conclusion = "No models could be compared."
    lines = ["Model prediction accuracy comparison", "=" * 37, ""]
    if not df.empty:
        lines.append(df.to_string(index=False, float_format=lambda x: f"{x:.6g}"))
        lines.append("")
        best = df.loc[df["MSE_total"].idxmin()]
        conclusion = (f"Best model by total MSE: {best['model']} "
                      f"(MSE = {best['MSE_total']:.6g}, MAE = {best['MAE_total']:.6g}).")
        lines.append(conclusion)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return conclusion


# ---------------------------------------------------------------------------
# Latent-period infectiousness comparison
# ---------------------------------------------------------------------------
def run_latent_period_comparison(base_config: Optional[Dict[str, Any]] = None,
                                 infectious_factor: Optional[float] = None) -> pd.DataFrame:
    """Compare SEIR runs with and without infectiousness during the incubation period."""
    if infectious_factor is None:
        infectious_factor = project_config.DEFAULT_CONFIG["estimation"]["latent_infectious_factor"]
    base = project_config.resolve_config("seir", base_config)
    scenarios = {
        "no_incubation_infectiousness": 0.0,
        "with_incubation_infectiousness": float(infectious_factor),
    }
    rows = []
    for name, eps in scenarios.items():
        cfg = copy.deepcopy(base)
        cfg["latent_infectiousness"] = eps
        out = _seir_outputs(cfg)
        rows.append({"scenario": name, "latent_infectiousness": eps, **out})
    return pd.DataFrame(rows)


def write_latent_period_comparison(df: pd.DataFrame, path) -> List[str]:
    """Write the latent-period comparison file; returns the interpretation lines."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Latent period infectiousness comparison", "=" * 39, ""]
    lines.append(df.to_string(index=False, float_format=lambda x: f"{x:.6g}"))
    interpretation: List[str] = []
    if len(df) == 2:
        a, b = df.iloc[0], df.iloc[1]
        interpretation.append(
            f"Peak infectious count changes by {_pct(b['peak_I'], a['peak_I']):.2f}% and "
            f"final epidemic size by {_pct(b['final_size'], a['final_size']):.2f}% when exposed "
            f"individuals are infectious (factor {b['latent_infectiousness']:.2f}).")
        interpretation.append(
            f"Basic reproduction number rises from {a['R0']:.3f} to {b['R0']:.3f}.")
    lines.append("")
    lines.extend(interpretation)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return interpretation


# ---------------------------------------------------------------------------
# Spatial isolation strategy analysis
# ---------------------------------------------------------------------------
def run_spatial_isolation_analysis(base_config: Optional[Dict[str, Any]] = None,
                                   strategies: Optional[Dict[str, Tuple[float, float]]] = None
                                   ) -> pd.DataFrame:
    """Run the spatial model under several isolation strategies and compare outcomes."""
    strategies = strategies or SPATIAL_ISOLATION_STRATEGIES
    base = project_config.resolve_config("spatial", base_config)
    rows = []
    for name, (v1, v2) in strategies.items():
        cfg = copy.deepcopy(base)
        cfg["v1"] = float(v1)
        cfg["v2"] = float(v2)
        result = SpatialBrownianModel(cfg).run_simulation()
        peak_i, peak_day = _peak(result["I"])
        total = float(result["E"][-1] + result["I"][-1] + result["R"][-1])
        rows.append({
            "strategy": name, "v1": v1, "v2": v2,
            "peak_I": peak_i, "peak_day": float(peak_day),
            "final_R": float(result["R"][-1]),
            "total_infected": total,
            "mean_isolated": float(np.mean(result["isolated"])),
        })
    df = pd.DataFrame(rows)
    if not df.empty and "no_isolation" in set(df["strategy"]):
        baseline = float(df.loc[df["strategy"] == "no_isolation", "total_infected"].iloc[0])
        df["inhibition_pct"] = (1.0 - df["total_infected"] / baseline) * 100.0 if baseline > 0 else np.nan
    return df
