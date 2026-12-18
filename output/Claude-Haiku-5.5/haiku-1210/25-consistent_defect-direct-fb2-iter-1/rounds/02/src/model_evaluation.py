"""Sensitivity analysis, prediction-error comparison, latent-period comparison,
spatial isolation-strategy comparison and result consistency checks."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger(__name__)

PERTURBATIONS = (0.8, 0.9, 1.0, 1.1, 1.2)

SIR_BASE = {"N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
            "R0": 0, "days": 100, "dt": 1.0}
SEIR_BASE = {"N": 10000, "S0": 9999, "E0": 0, "I0": 1, "R0": 0,
             "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
             "days": 160, "dt": 1.0}


def summarize_epidemic(time, infectious, removed) -> Dict[str, float]:
    """Peak infectious count, day of the peak and final removed count."""
    idx = int(np.argmax(infectious))
    return {
        "peak_I": float(infectious[idx]),
        "peak_day": int(np.asarray(time)[idx]),
        "final_R": float(removed[-1]),
    }


def _sensitivity_rows(model_name, base, params, model_factory) -> List[dict]:
    rows = []
    for param in params:
        for factor in PERTURBATIONS:
            cfg = dict(base)
            cfg[param] = base[param] * factor
            model = model_factory(cfg)
            res = model.run_simulation()
            row = {"model": model_name, "parameter": param, "factor": factor,
                   "value": cfg[param]}
            row.update(summarize_epidemic(res["time"], res["I"], res["R"]))
            row["R0"] = model.basic_reproduction_number()
            rows.append(row)
    return rows


def sensitivity_analysis(output_csv, summary_path) -> pd.DataFrame:
    """Vary each key parameter by -20%..+20% and record the epidemic metrics.

    Writes results/sensitivity_analysis.csv and a summary text file with the
    normalised sensitivity coefficient S = (dPeak/Peak) / (dParam/Param)
    estimated from the -10% and +10% runs.
    """
    rows = _sensitivity_rows("SIR", SIR_BASE, ("beta", "gamma"), SIRModel)
    rows += _sensitivity_rows("SEIR", SEIR_BASE, ("beta", "sigma", "gamma", "r"), SEIRModel)
    df = pd.DataFrame(rows)
    output_csv = Path(output_csv)
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_csv, index=False)

    lines = ["Sensitivity analysis summary",
             "Coefficient = (relative change of output) / (relative change of parameter),",
             "estimated from the -10% and +10% perturbations.", ""]
    for model_name, group in df.groupby("model", sort=False):
        for param, sub in group.groupby("parameter", sort=False):
            lo = sub[np.isclose(sub["factor"], 0.9)].iloc[0]
            hi = sub[np.isclose(sub["factor"], 1.1)].iloc[0]
            base_row = sub[np.isclose(sub["factor"], 1.0)].iloc[0]
            d_param = (hi["value"] - lo["value"]) / base_row["value"] if base_row["value"] else np.nan
            for out in ("peak_I", "final_R"):
                ref = base_row[out]
                if ref and d_param and not np.isnan(d_param):
                    coeff = ((hi[out] - lo[out]) / ref) / d_param
                else:
                    coeff = float("nan")
                lines.append(f"{model_name:5s} {param:6s} {out:7s} sensitivity = {coeff:+.4f}")
    Path(summary_path).parent.mkdir(parents=True, exist_ok=True)
    Path(summary_path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return df


def prediction_errors(observed, predicted) -> Tuple[float, float]:
    """Return (MSE, MAE) between observed and predicted series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(obs.size, pred.size)
    if n == 0:
        raise ValueError("Empty series passed to prediction_errors")
    diff = pred[:n] - obs[:n]
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def compare_models(observed_I, predictions: Dict[str, np.ndarray], output_path) -> pd.DataFrame:
    """Compare model predictions of active infectious cases using MSE and MAE."""
    rows = []
    for name, pred in predictions.items():
        mse, mae = prediction_errors(observed_I, pred)
        rows.append({"model": name, "MSE": mse, "MAE": mae, "RMSE": float(np.sqrt(mse))})
    df = pd.DataFrame(rows).sort_values("MSE").reset_index(drop=True)
    lines = ["Model comparison: prediction errors on active infectious cases", ""]
    lines.append(f"{'model':<10}{'MSE':>18}{'MAE':>16}{'RMSE':>16}")
    for _, row in df.iterrows():
        lines.append(f"{row['model']:<10}{row['MSE']:>18.4f}{row['MAE']:>16.4f}{row['RMSE']:>16.4f}")
    if len(df):
        lines.append("")
        lines.append(f"Conclusion: {df.iloc[0]['model']} has the lowest MSE and is the most accurate "
                     "of the compared models on this data.")
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    Path(output_path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return df


def latent_period_comparison(output_path, eps: float = 0.5) -> pd.DataFrame:
    """Compare SEIR runs with a non-infectious (eps=0) and infectious (eps) latent period."""
    rows = []
    for label, value in (("non-infectious latent period", 0.0),
                         ("infectious latent period", eps)):
        cfg = dict(SEIR_BASE)
        cfg["latent_infectiousness"] = value
        res = SEIRModel(cfg).run_simulation()
        row = {"scenario": label, "latent_infectiousness": value}
        row.update(summarize_epidemic(res["time"], res["I"], res["R"]))
        row["total_infected"] = float(cfg["N"] - res["S"][-1])
        rows.append(row)
    df = pd.DataFrame(rows)
    lines = ["Comparison of infectiousness during the incubation (latent) period",
             f"Latent-period transmission factor compared: 0 vs {eps}", ""]
    for _, row in df.iterrows():
        lines.append(
            f"{row['scenario']}: latent_infectiousness={row['latent_infectiousness']:.2f}, "
            f"peak_I={row['peak_I']:.1f} (day {row['peak_day']}), "
            f"final_R={row['final_R']:.1f}, total_infected={row['total_infected']:.1f}"
        )
    if len(df) == 2:
        extra = df.iloc[1]["total_infected"] - df.iloc[0]["total_infected"]
        lines.append("")
        lines.append(f"Additional total infections when the latent period is infectious: {extra:+.1f}")
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    Path(output_path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return df


def spatial_strategy_comparison(base_config: dict, output_path) -> pd.DataFrame:
    """Run the spatial model under different isolation strategies (same seed)."""
    strategies = {
        "no isolation": {"v1": 0.0, "v2": 0.0},
        "exposed isolation only (v1)": {"v2": 0.0},
        "infectious isolation only (v2)": {"v1": 0.0},
        "both isolation strategies": {},
    }
    rows = []
    for name, override in strategies.items():
        cfg = dict(base_config)
        cfg.update(override)
        res = SpatialBrownianModel(cfg).run_simulation()
        row = {"strategy": name}
        row.update(summarize_epidemic(res["time"], res["I"], res["R"]))
        row["total_infections"] = res["total_infections"]
        row["mean_isolated"] = float(np.mean(res["isolated"]))
        rows.append(row)
    df = pd.DataFrame(rows)
    baseline = float(df.iloc[0]["total_infections"]) or 1.0
    lines = ["Spatial model: inhibition of transmission by isolation strategies", ""]
    for _, row in df.iterrows():
        reduction = 100.0 * (baseline - row["total_infections"]) / baseline
        lines.append(
            f"{row['strategy']}: peak_I={row['peak_I']:.1f} (day {row['peak_day']}), "
            f"total_infections={row['total_infections']}, mean_isolated={row['mean_isolated']:.1f}, "
            f"reduction_vs_no_isolation={reduction:.1f}%"
        )
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    Path(output_path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return df


def check_consistency(result: dict, population: float, tol: float = 1e-3) -> List[str]:
    """Result-data consistency checks: finite, non-negative, compartments sum to N.

    Works for any model result that contains compartment arrays S, E, I, R
    (and optionally Sq, Eq, H, which are included in the sum when present).
    """
    issues: List[str] = []
    keys = [k for k in ("S", "E", "I", "R", "Sq", "Eq", "H") if k in result]
    if not keys:
        return ["No compartment arrays found"]
    lengths = {len(np.asarray(result[k])) for k in keys}
    if len(lengths) != 1:
        issues.append("Compartment arrays have different lengths")
    total = np.zeros(next(iter(lengths)))
    for key in keys:
        arr = np.asarray(result[key], dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"Non-finite values in {key}")
        if np.any(arr < -tol):
            issues.append(f"Negative values in {key}")
        total += arr
    if np.any(np.abs(total - population) > tol * max(1.0, population)):
        issues.append(f"Compartments do not sum to N={population} (max deviation "
                      f"{float(np.max(np.abs(total - population))):.4g})")
    return issues


def write_text_report(path, sections: Sequence[Tuple[str, Sequence[str]]]) -> Path:
    """Write a multi-section plain-text report."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Analysis summary", "=" * 60, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
