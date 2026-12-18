"""Model evaluation: sensitivity analysis, prediction errors and latent-period comparison."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from models.base import integrate_euler
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from parameter_estimation import fit_seir, fit_sir, simulate_seir, simulate_sir
from reporting import write_text_report
from validation import check_finite_array, require_positive

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = {"SIR": ("beta", "gamma"), "SEIR": ("beta", "sigma", "gamma")}
SENSITIVITY_METRICS = ("peak_infected", "final_recovered")
DEFAULT_FACTORS = (0.5, 0.8, 1.0, 1.2, 1.5)


def _run_summary(model_name: str, config: dict) -> dict:
    """Run one model and summarise the epidemic curve."""
    if model_name == "SIR":
        model = SIRModel(config)
        res = model.run_simulation()
        time = np.arange(len(res["I"]), dtype=float)
    else:
        model = SEIRModel(config)
        res = model.run_simulation()
        time = res["time"]
    infected = res["I"]
    idx = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[idx]),
        "peak_day": float(time[idx]),
        "final_recovered": float(res["R"][-1]),
        "final_susceptible": float(res["S"][-1]),
    }


def sensitivity_analysis(sir_config: dict, seir_config: dict,
                         factors: Sequence[float] = DEFAULT_FACTORS) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Vary each parameter by the given multiplicative factors and record outputs.

    Returns (raw results table, normalised sensitivity indices table).
    """
    base_configs = {"SIR": sir_config, "SEIR": seir_config}
    rows = []
    for model_name, params in SENSITIVITY_PARAMETERS.items():
        base = base_configs[model_name]
        for param in params:
            base_value = require_positive(param, base[param])
            for factor in factors:
                factor_value = require_positive("factor", factor)
                cfg = dict(base)
                cfg[param] = base_value * factor_value
                row = {
                    "model": model_name,
                    "parameter": param,
                    "factor": float(factor_value),
                    "value": cfg[param],
                    "R0": cfg["beta"] / cfg["gamma"],
                }
                row.update(_run_summary(model_name, cfg))
                rows.append(row)
    df = pd.DataFrame(rows)
    return df, compute_sensitivity_indices(df)


def _lookup(group: pd.DataFrame, factor: float, metric: str) -> float:
    selected = group.loc[np.isclose(group["factor"], factor), metric]
    return float(selected.iloc[0]) if len(selected) else float("nan")


def compute_sensitivity_indices(df: pd.DataFrame) -> pd.DataFrame:
    """Normalised sensitivity index S = (Y(1.2p) - Y(0.8p)) / (0.4 * Y(p))."""
    records = []
    for (model_name, param), group in df.groupby(["model", "parameter"]):
        for metric in SENSITIVITY_METRICS:
            base = _lookup(group, 1.0, metric)
            lo = _lookup(group, 0.8, metric)
            hi = _lookup(group, 1.2, metric)
            if np.isnan(base) or np.isnan(lo) or np.isnan(hi) or base == 0:
                index = float("nan")
            else:
                index = (hi - lo) / (0.4 * base)
            records.append({"model": model_name, "parameter": param, "metric": metric, "index": index})
    return pd.DataFrame(records, columns=["model", "parameter", "metric", "index"])


def save_sensitivity_outputs(df: pd.DataFrame, indices: pd.DataFrame,
                             csv_path, summary_path) -> None:
    """Write the sensitivity CSV and a text summary."""
    csv_file = Path(csv_path)
    csv_file.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_file, index=False, float_format="%.6g")
    lines = [
        "Sensitivity analysis summary",
        "Normalised index S = (Y(1.2p) - Y(0.8p)) / (0.4 Y(p))",
        "",
    ]
    for row in indices.itertuples(index=False):
        lines.append(f"{row.model:5s} {row.parameter:6s} {row.metric:16s} S = {row.index:.4g}")
    valid = indices.dropna(subset=["index"])
    if not valid.empty:
        lines.append("")
        for metric in SENSITIVITY_METRICS:
            subset = valid[valid["metric"] == metric]
            if subset.empty:
                continue
            top = subset.loc[subset["index"].abs().idxmax()]
            lines.append(
                f"Most influential parameter for {metric}: {top['model']} {top['parameter']} "
                f"(S = {top['index']:.4g})"
            )
    write_text_report(summary_path, lines)


def _nan_metrics() -> dict:
    return {"mse_I": float("nan"), "mae_I": float("nan"), "mse_R": float("nan"), "mae_R": float("nan")}


def _metrics(obs_I, obs_R, pred_I, pred_R) -> dict:
    """Mean squared and mean absolute errors for infectious and recovered series."""
    obs_I = np.asarray(obs_I, dtype=float)
    obs_R = np.asarray(obs_R, dtype=float)
    if pred_I is None or pred_R is None:
        return _nan_metrics()
    pred_I = np.asarray(pred_I, dtype=float)
    pred_R = np.asarray(pred_R, dtype=float)
    if pred_I.shape != obs_I.shape or pred_R.shape != obs_R.shape:
        return _nan_metrics()
    if not (np.all(np.isfinite(pred_I)) and np.all(np.isfinite(pred_R))):
        return _nan_metrics()
    e_I = pred_I - obs_I
    e_R = pred_R - obs_R
    return {
        "mse_I": float(np.mean(e_I ** 2)),
        "mae_I": float(np.mean(np.abs(e_I))),
        "mse_R": float(np.mean(e_R ** 2)),
        "mae_R": float(np.mean(np.abs(e_R))),
    }


def model_comparison(I_obs, R_obs, E_obs, population, holdout_fraction: float = 0.3) -> dict:
    """Compare SIR, SEIR and a persistence baseline by in-sample and holdout errors."""
    I_arr = check_finite_array("I_obs", I_obs)
    R_arr = check_finite_array("R_obs", R_obs)
    E_arr = check_finite_array("E_obs", E_obs)
    n = I_arr.size
    if not 0 < holdout_fraction < 1:
        raise ValueError("holdout_fraction must lie in (0, 1)")
    split = n - max(1, int(round(n * holdout_fraction)))
    if split < 3:
        raise ValueError("not enough data for a holdout evaluation")
    N = require_positive("population", population)
    E0 = float(E_arr[0])
    I0 = max(float(I_arr[0]), 1.0)
    R0 = float(R_arr[0])
    times = np.arange(n, dtype=float)

    # In-sample evaluation.
    fit_sir_full = fit_sir(I_arr, R_arr, N)
    fit_seir_full = fit_seir(I_arr, R_arr, N, E0)
    persist_I = np.concatenate(([I_arr[0]], I_arr[:-1]))
    persist_R = np.concatenate(([R_arr[0]], R_arr[:-1]))
    in_sample = {
        "SIR": _metrics(I_arr, R_arr, fit_sir_full["fitted"]["I"], fit_sir_full["fitted"]["R"]),
        "SEIR": _metrics(I_arr, R_arr, fit_seir_full["fitted"]["I"], fit_seir_full["fitted"]["R"]),
        "Persistence baseline": _metrics(I_arr, R_arr, persist_I, persist_R),
    }

    # Holdout evaluation: fit on the first part, predict the whole horizon, score the tail.
    holdout = {}
    fit_h_sir = fit_sir(I_arr[:split], R_arr[:split], N)
    p = fit_h_sir["parameters"]
    sim_sir = simulate_sir(p["beta"], p["gamma"], N, I0, R0, times)
    holdout["SIR"] = _metrics(
        I_arr[split:], R_arr[split:],
        None if sim_sir is None else sim_sir["I"][split:],
        None if sim_sir is None else sim_sir["R"][split:],
    )
    fit_h_seir = fit_seir(I_arr[:split], R_arr[:split], N, E0)
    q = fit_h_seir["parameters"]
    sim_seir = simulate_seir(q["beta"], q["sigma"], q["gamma"], N, E0, I0, R0, times)
    holdout["SEIR"] = _metrics(
        I_arr[split:], R_arr[split:],
        None if sim_seir is None else sim_seir["I"][split:],
        None if sim_seir is None else sim_seir["R"][split:],
    )
    holdout["Persistence baseline"] = _metrics(
        I_arr[split:], R_arr[split:],
        np.full(n - split, I_arr[split - 1]),
        np.full(n - split, R_arr[split - 1]),
    )

    best_model = None
    best_score = float("inf")
    for name, m in holdout.items():
        score = m["mae_I"] + m["mae_R"]
        if np.isfinite(score) and score < best_score:
            best_score = score
            best_model = name
    return {
        "n": n,
        "split": split,
        "in_sample": in_sample,
        "holdout": holdout,
        "best_model_holdout": best_model,
        "fitted_parameters": {"SIR": fit_sir_full["parameters"], "SEIR": fit_seir_full["parameters"]},
    }


def write_model_comparison(result: dict, path) -> Path:
    """Write MSE and MAE results for each model to a text file."""
    lines = ["Model prediction comparison", "=" * 40, f"Observations: {result['n']}", ""]
    for section in ("in_sample", "holdout"):
        title = "In-sample fit" if section == "in_sample" else (
            f"Holdout prediction (training on first {result['split']} days)")
        lines.append(title)
        lines.append("-" * len(title))
        for name, m in result[section].items():
            lines.append(
                f"{name:22s} MSE(I)={m['mse_I']:.6g} MAE(I)={m['mae_I']:.6g} "
                f"MSE(R)={m['mse_R']:.6g} MAE(R)={m['mae_R']:.6g}"
            )
        lines.append("")
    lines.append(f"Best model on holdout (MAE(I)+MAE(R)): {result['best_model_holdout']}")
    return write_text_report(path, lines)


def _epidemic_summary(time, S, I, R, population) -> dict:
    idx = int(np.argmax(I))
    return {
        "peak_infected": float(I[idx]),
        "peak_day": float(time[idx]),
        "final_recovered": float(R[-1]),
        "total_infected": float(population - S[-1]),
    }


def latent_period_comparison(seir_config: dict, relative_infectiousness: float = 0.5) -> dict:
    """Compare SEIR with non-infectious latent period against infectious latent period.

    In the second model, exposed individuals transmit with relative weight
    ``relative_infectiousness``.
    """
    eps = float(relative_infectiousness)
    if eps < 0:
        raise ValueError("relative_infectiousness must be >= 0")
    model = SEIRModel(seir_config)
    without = model.run_simulation()
    time = without["time"]

    def rhs(y):
        S, E, I, R = y
        new = model.beta * S * (I + eps * E) / model.N
        return np.array(
            [-new, new - model.sigma * E, model.sigma * E - model.gamma * I, model.gamma * I]
        )

    y0 = np.array([model.S0, model.E0, model.I0, model.R0], dtype=float)
    traj = integrate_euler(rhs, y0, model.days, model.dt)
    with_latent = {"S": traj[:, 0], "E": traj[:, 1], "I": traj[:, 2], "R": traj[:, 3]}
    return {
        "relative_infectiousness": eps,
        "R0_basic": float(model.basic_reproduction_number),
        "without_latent_infectiousness": _epidemic_summary(
            time, without["S"], without["I"], without["R"], model.N),
        "with_latent_infectiousness": _epidemic_summary(
            time, with_latent["S"], with_latent["I"], with_latent["R"], model.N),
        "max_abs_difference_I": float(np.max(np.abs(with_latent["I"] - without["I"]))),
    }


def write_latent_period_comparison(result: dict, path) -> Path:
    """Write the latent-period comparison to a text file."""
    lines = [
        "Latent period infectiousness comparison",
        "=" * 40,
        f"Relative infectiousness of exposed individuals: {result['relative_infectiousness']}",
        f"Basic reproduction number R0 = {result['R0_basic']:.4f}",
        "",
    ]
    for key, title in (
        ("without_latent_infectiousness", "Exposed individuals not infectious"),
        ("with_latent_infectiousness", "Exposed individuals infectious"),
    ):
        s = result[key]
        lines.append(title)
        lines.append(f"  peak infected = {s['peak_infected']:.4f} on day {s['peak_day']:.0f}")
        lines.append(f"  final recovered = {s['final_recovered']:.4f}")
        lines.append(f"  total infected = {s['total_infected']:.4f}")
        lines.append("")
    lines.append(f"Maximum absolute difference in I(t): {result['max_abs_difference_I']:.6g}")
    return write_text_report(path, lines)
