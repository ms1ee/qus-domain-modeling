"""Model evaluation: sensitivity analysis, prediction comparison, latent-period study,
and isolation-strategy analysis for the spatial model."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

import config as settings
from models._common import clip_nonnegative, rk4_integrate
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger(__name__)


# ----------------------------------------------------------------------
# Metrics
# ----------------------------------------------------------------------
def mean_squared_error(observed, predicted) -> float:
    """Mean squared error between two equal-length arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted arrays must have the same shape")
    return float(np.mean((obs - pred) ** 2))


def mean_absolute_error(observed, predicted) -> float:
    """Mean absolute error between two equal-length arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted arrays must have the same shape")
    return float(np.mean(np.abs(obs - pred)))


def peak_summary(series) -> Tuple[float, int]:
    """Return (peak value, day of peak) for a daily series."""
    arr = np.asarray(series, dtype=float)
    idx = int(np.argmax(arr))
    return float(arr[idx]), idx


def _param(fit: dict, name: str) -> float:
    return float(fit["estimates"][fit["parameter_names"].index(name)])


# ----------------------------------------------------------------------
# Sensitivity analysis
# ----------------------------------------------------------------------
def _run_model(model_name: str, config: dict) -> Tuple[dict, float]:
    if model_name == "SIR":
        model = SIRModel(config)
    elif model_name == "SEIR":
        model = SEIRModel(config)
    else:
        raise ValueError(f"unknown model {model_name}")
    result = model.run_simulation()
    return result, float(model.basic_reproduction_number)


def _sensitivity_index(base: float, value: float, factor: float) -> float:
    """Normalised sensitivity: relative change of output divided by relative change of parameter."""
    if factor == 1.0 or base == 0:
        return 0.0
    return ((value - base) / base) / (factor - 1.0)


def run_sensitivity_analysis(csv_path, summary_path, factors: Optional[Sequence[float]] = None) -> pd.DataFrame:
    """Vary each model parameter by the given factors and record the outputs.

    The SEIR model uses the PRD defaults. The SIR model uses beta=0.3 so that an
    epidemic occurs (with the PRD value beta=0.05 the basic reproduction number is 0.5
    and no outbreak develops, which makes the sensitivity uninformative).
    """
    factors = list(factors) if factors is not None else list(settings.SENSITIVITY_FACTORS)
    specs = [
        ("SEIR", dict(settings.SEIR_CONFIG), ["beta", "sigma", "gamma", "r"]),
        ("SIR", {**settings.SIR_CONFIG, "beta": 0.3}, ["beta", "gamma"]),
    ]
    rows = []
    for model_name, base_cfg, params in specs:
        base_result, base_r0 = _run_model(model_name, base_cfg)
        base_peak, _ = peak_summary(base_result["I"])
        base_final = float(base_result["R"][-1])
        for param in params:
            for factor in factors:
                cfg = dict(base_cfg)
                cfg[param] = float(base_cfg[param]) * factor
                result, r0 = _run_model(model_name, cfg)
                peak, peak_day = peak_summary(result["I"])
                final = float(result["R"][-1])
                rows.append(
                    {
                        "model": model_name,
                        "parameter": param,
                        "factor": factor,
                        "parameter_value": cfg[param],
                        "R0_basic": r0,
                        "peak_infected": peak,
                        "peak_day": peak_day,
                        "final_recovered": final,
                        "sensitivity_peak_infected": _sensitivity_index(base_peak, peak, factor),
                        "sensitivity_final_recovered": _sensitivity_index(base_final, final, factor),
                    }
                )
    table = pd.DataFrame(rows)
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(csv_path, index=False, float_format="%.6g")

    lines = ["Sensitivity analysis summary", "=" * 60]
    lines.append("Sensitivity index = (relative change of output) / (relative change of parameter).")
    lines.append("Ranking by mean absolute index over non-base factors (final recovered):")
    ranking = []
    for (model_name, param), group in table[table["factor"] != 1.0].groupby(["model", "parameter"]):
        ranking.append(
            (
                model_name,
                param,
                float(group["sensitivity_final_recovered"].abs().mean()),
                float(group["sensitivity_peak_infected"].abs().mean()),
            )
        )
    ranking.sort(key=lambda item: item[2], reverse=True)
    for model_name, param, final_idx, peak_idx in ranking:
        lines.append(
            f"  {model_name:5s} {param:6s} mean|S_final|={final_idx:.4f}  mean|S_peak|={peak_idx:.4f}"
        )
    lines.append("")
    lines.append("SIR base case uses beta=0.3 (PRD value beta=0.05 gives R0=0.5, no outbreak).")
    summary_path = Path(summary_path)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return table


# ----------------------------------------------------------------------
# Prediction comparison
# ----------------------------------------------------------------------
def compare_predictions(
    observed: Dict[str, np.ndarray],
    population: float,
    sir_fit: dict,
    seir_fit: dict,
    output_path,
) -> dict:
    """Compare SIR and SEIR fits (and a persistence baseline) against observed I and R."""
    I_obs = np.asarray(observed["I"], dtype=float)
    R_obs = np.asarray(observed["R"], dtype=float)
    E_obs = np.asarray(observed["E"], dtype=float) if "E" in observed else None
    days = len(I_obs) - 1
    N = float(population)

    I0 = max(float(I_obs[0]), 1.0)
    R0v = max(float(R_obs[0]), 0.0)
    sir_pred = SIRModel(
        {
            "N": N,
            "beta": _param(sir_fit, "beta"),
            "gamma": _param(sir_fit, "gamma"),
            "S0": N - I0 - R0v,
            "I0": I0,
            "R0": R0v,
            "days": days,
            "dt": 1.0,
        }
    ).run_simulation()

    E0 = max(float(E_obs[0]), 0.0) if E_obs is not None else 0.0
    seir_pred = SEIRModel(
        {
            "N": N,
            "beta": _param(seir_fit, "beta_eff"),
            "r": 1.0,
            "sigma": _param(seir_fit, "sigma"),
            "gamma": _param(seir_fit, "gamma"),
            "S0": N - E0 - I0 - R0v,
            "E0": E0,
            "I0": I0,
            "R0": R0v,
            "days": days,
            "dt": 1.0,
        }
    ).run_simulation()

    persistence_I = np.concatenate([[I_obs[0]], I_obs[:-1]])
    persistence_R = np.concatenate([[R_obs[0]], R_obs[:-1]])

    predictions = {
        "SIR (fitted)": (sir_pred["I"], sir_pred["R"]),
        "SEIR (fitted)": (seir_pred["I"], seir_pred["R"]),
        "Persistence baseline": (persistence_I, persistence_R),
    }
    metrics = {}
    for name, (pred_I, pred_R) in predictions.items():
        metrics[name] = {
            "MSE_I": mean_squared_error(I_obs, pred_I),
            "MAE_I": mean_absolute_error(I_obs, pred_I),
            "MSE_R": mean_squared_error(R_obs, pred_R),
            "MAE_R": mean_absolute_error(R_obs, pred_R),
        }

    ranking = sorted(metrics, key=lambda m: metrics[m]["MSE_I"] + metrics[m]["MSE_R"])
    lines = ["Model prediction error comparison", "=" * 60]
    lines.append("Errors are computed against observed daily infectious (I) and removed (R) counts.")
    lines.append("")
    lines.append(f"{'model':24s}{'MSE_I':>16s}{'MAE_I':>16s}{'MSE_R':>16s}{'MAE_R':>16s}")
    for name in predictions:
        m = metrics[name]
        lines.append(
            f"{name:24s}{m['MSE_I']:16.4e}{m['MAE_I']:16.4e}{m['MSE_R']:16.4e}{m['MAE_R']:16.4e}"
        )
    lines.append("")
    lines.append("Ranking by total MSE (best first): " + " > ".join(ranking))
    lines.append("")
    lines.append("Model fit assessment:")
    best = ranking[0]
    lines.append(f"  Best-fitting model on this data: {best}.")
    lines.append("  Persistence baseline shows the error of a naive one-day-ahead forecast.")
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"metrics": metrics, "ranking": ranking}


# ----------------------------------------------------------------------
# Latent-period infectiousness
# ----------------------------------------------------------------------
def simulate_latent_infectiousness(config: dict, eps: float) -> np.ndarray:
    """SEIR where exposed individuals transmit with relative infectiousness ``eps``.

    eps = 0 gives the standard SEIR model (no infectiousness during incubation).
    Returns array (days+1, 4) with S, E, I, R.
    """
    N = float(config["N"])
    beta_eff = float(config["beta"]) * float(config["r"])
    sigma = float(config["sigma"])
    gamma = float(config["gamma"])

    def deriv(y: np.ndarray) -> np.ndarray:
        S, E, I, _ = y
        new = beta_eff * S * (I + eps * E) / N
        return np.array([-new, new - sigma * E, sigma * E - gamma * I, gamma * I])

    y0 = np.array([config["S0"], config["E0"], config["I0"], config["R0"]], dtype=float)
    return rk4_integrate(deriv, y0, int(config["days"]), float(config["dt"]), project=clip_nonnegative)


def latent_period_comparison(output_path, eps_values: Optional[Sequence[float]] = None) -> pd.DataFrame:
    """Compare SEIR variants with and without infectiousness during the incubation period."""
    eps_values = list(eps_values) if eps_values is not None else list(settings.LATENT_INFECTIOUSNESS_VALUES)
    cfg = dict(settings.SEIR_CONFIG)
    rows = []
    for eps in eps_values:
        traj = simulate_latent_infectiousness(cfg, eps)
        I = traj[:, 2]
        R = traj[:, 3]
        S = traj[:, 0]
        peak, peak_day = peak_summary(I)
        r0 = cfg["beta"] * cfg["r"] * (eps / cfg["sigma"] + 1.0 / cfg["gamma"])
        rows.append(
            {
                "exposed_infectiousness": eps,
                "variant": "no latent infectiousness" if eps == 0 else "latent infectiousness",
                "R0_basic": r0,
                "peak_infected": peak,
                "peak_day": peak_day,
                "final_recovered": float(R[-1]),
                "total_infected": float(cfg["N"] - S[-1]),
            }
        )
    table = pd.DataFrame(rows)
    lines = ["Latent-period infectiousness comparison", "=" * 60]
    lines.append(
        "Baseline SEIR parameters: "
        + ", ".join(f"{k}={cfg[k]}" for k in ("N", "beta", "sigma", "gamma", "r", "days"))
    )
    lines.append("R0 = beta*r*(eps/sigma + 1/gamma); eps is the relative infectiousness of exposed individuals.")
    lines.append("")
    lines.append(table.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
    lines.append("")
    eps0 = table[table["exposed_infectiousness"] == 0].iloc[0]
    for _, row in table.iterrows():
        if row["exposed_infectiousness"] == 0:
            continue
        lines.append(
            f"eps={row['exposed_infectiousness']:.2f}: peak infected changes by "
            f"{(row['peak_infected'] - eps0['peak_infected']) / max(eps0['peak_infected'], 1e-12):+.1%}, "
            f"final size changes by "
            f"{(row['final_recovered'] - eps0['final_recovered']) / max(eps0['final_recovered'], 1e-12):+.1%}."
        )
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return table


# ----------------------------------------------------------------------
# Isolation strategies for the spatial model
# ----------------------------------------------------------------------
ISOLATION_STRATEGIES = {
    "no_isolation": {"isolation_enabled": False},
    "exposed_isolation_only": {"isolation_enabled": True, "v2": 0.0},
    "infectious_isolation_only": {"isolation_enabled": True, "v1": 0.0},
    "full_isolation": {"isolation_enabled": True},
}


def run_isolation_strategies(base_config: Optional[dict] = None) -> Dict[str, dict]:
    """Run the spatial model under each isolation strategy with identical seeds."""
    base = dict(settings.SPATIAL_CONFIG if base_config is None else base_config)
    summary = {}
    population = int(base["num_individuals"])
    for name, overrides in ISOLATION_STRATEGIES.items():
        cfg = {**base, **overrides}
        model = SpatialBrownianModel(cfg)
        result = model.run_simulation()
        peak, peak_day = peak_summary(result["I"])
        summary[name] = {
            "peak_infected": peak,
            "peak_day": float(peak_day),
            "final_recovered": float(result["R"][-1]),
            "total_infected": float(population - result["S"][-1]),
            "max_isolated": float(np.max(result["isolated"])),
        }
        logger.info(
            "isolation strategy %s: peak=%d, total infected=%d",
            name,
            int(peak),
            int(population - result["S"][-1]),
        )
    return summary
