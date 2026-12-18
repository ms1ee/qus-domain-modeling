"""Parameter estimation for the SI, SIR and SEIR models fitted to the processed data.

Fits use bounded nonlinear least squares (scipy.optimize.least_squares) with several
starting points; the best solution is kept. Standard errors come from the Jacobian at
the solution and are approximate (residuals are scaled by the largest observed value).
"""

import itertools
import logging
import math
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

Z_95 = 1.96
LOWER_BOUND = 1e-6


def compute_metrics(observed, predicted) -> Dict[str, float]:
    """MSE, MAE, RMSE and R^2 of ``predicted`` against ``observed``."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    err = pred - obs
    mse = float(np.mean(err ** 2))
    mae = float(np.mean(np.abs(err)))
    ss_tot = float(np.sum((obs - obs.mean()) ** 2))
    ss_res = float(np.sum(err ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    return {"mse": mse, "mae": mae, "rmse": math.sqrt(mse), "r2": r2}


def _scale(values) -> float:
    return max(1.0, float(np.max(np.abs(values))))


def _parameter_errors(residuals: np.ndarray, jacobian: np.ndarray, n_params: int) -> np.ndarray:
    """Standard errors from the Gauss-Newton covariance estimate."""
    dof = max(len(residuals) - n_params, 1)
    s2 = float(np.sum(residuals ** 2) / dof)
    try:
        cov = s2 * np.linalg.pinv(jacobian.T @ jacobian)
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except (np.linalg.LinAlgError, ValueError):
        return np.full(n_params, np.nan)


def _multistart_least_squares(residual: Callable, starts: Sequence, lower, upper):
    """Run bounded least squares from every starting point and keep the best fit."""
    best = None
    for x0 in starts:
        try:
            res = least_squares(
                residual,
                np.asarray(x0, dtype=float),
                bounds=(np.asarray(lower, float), np.asarray(upper, float)),
                max_nfev=1000,
            )
        except (ValueError, ArithmeticError) as exc:
            logger.warning("optimisation from %s failed: %s", x0, exc)
            continue
        if not np.all(np.isfinite(res.fun)):
            continue
        if best is None or res.cost < best.cost:
            best = res
    if best is None:
        raise RuntimeError("parameter estimation failed for all starting points")
    if not best.success:
        logger.warning("optimiser reports: %s", best.message)
    return best


def _assemble(names: Sequence[str], res, predictions: Dict, observed: Dict) -> Dict:
    """Package a fit: parameters, errors, confidence intervals and metrics."""
    std = _parameter_errors(res.fun, res.jac, len(names))
    params = {name: float(v) for name, v in zip(names, res.x)}
    errors = {name: float(s) for name, s in zip(names, std)}
    ci95 = {
        name: (params[name] - Z_95 * errors[name], params[name] + Z_95 * errors[name])
        for name in names
    }
    metrics = {key: compute_metrics(observed[key], predictions[key]) for key in predictions}
    return {
        "params": params,
        "std_errors": errors,
        "ci95": ci95,
        "predictions": predictions,
        "metrics": metrics,
        "cost": float(res.cost),
        "success": bool(res.success),
    }


def fit_si(I_obs, N: float, dt: float = 0.1) -> Dict:
    """Estimate the effective transmission rate beta_eff = beta * r of the SI model."""
    I_obs = np.asarray(I_obs, dtype=float)
    days = len(I_obs) - 1
    I0 = max(float(I_obs[0]), 1.0)
    S0 = N - I0
    scale = _scale(I_obs)

    def simulate(beta_eff: float) -> np.ndarray:
        model = SIModel({"N": N, "beta": float(beta_eff), "r": 1.0,
                         "S0": S0, "I0": I0, "days": days, "dt": dt})
        return model.run_simulation()["I"]

    def residual(p: np.ndarray) -> np.ndarray:
        return (simulate(p[0]) - I_obs) / scale

    res = _multistart_least_squares(residual, [[0.05], [0.2], [0.5]], [LOWER_BOUND], [5.0])
    predictions = {"I": simulate(res.x[0])}
    return _assemble(["beta_eff"], res, predictions, {"I": I_obs})


def fit_sir(I_obs, R_obs, N: float, dt: float = 0.1) -> Dict:
    """Estimate beta and gamma of the SIR model from infectious and removed counts."""
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    days = len(I_obs) - 1
    I0 = max(float(I_obs[0]), 1.0)
    R0 = max(float(R_obs[0]), 0.0)
    S0 = N - I0 - R0
    if S0 < 0:
        raise ValueError("initial infectious and removed counts exceed the population")
    scale_i, scale_r = _scale(I_obs), _scale(R_obs)

    def simulate(params: np.ndarray) -> Dict[str, np.ndarray]:
        model = SIRModel({"N": N, "beta": float(params[0]), "gamma": float(params[1]),
                          "S0": S0, "I0": I0, "R0": R0, "days": days, "dt": dt})
        return model.run_simulation()

    def residual(p: np.ndarray) -> np.ndarray:
        out = simulate(p)
        return np.concatenate([(out["I"] - I_obs) / scale_i, (out["R"] - R_obs) / scale_r])

    starts = [[b, g] for b, g in itertools.product((0.1, 0.3, 0.6), (0.05, 0.2))]
    res = _multistart_least_squares(residual, starts, [LOWER_BOUND, LOWER_BOUND], [5.0, 2.0])
    out = simulate(res.x)
    result = _assemble(
        ["beta", "gamma"], res,
        {"I": out["I"], "R": out["R"]},
        {"I": I_obs, "R": R_obs},
    )
    result["R0"] = result["params"]["beta"] / result["params"]["gamma"]
    return result


def fit_seir(E_obs, I_obs, R_obs, N: float, dt: float = 0.1) -> Dict:
    """Estimate beta_eff = beta * r, sigma and gamma of the SEIR model."""
    E_obs = np.asarray(E_obs, dtype=float)
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    days = len(I_obs) - 1
    E0 = max(float(E_obs[0]), 0.0)
    I0 = max(float(I_obs[0]), 1.0)
    R0 = max(float(R_obs[0]), 0.0)
    S0 = N - E0 - I0 - R0
    if S0 < 0:
        raise ValueError("initial compartments exceed the population")
    scale_e, scale_i, scale_r = _scale(E_obs), _scale(I_obs), _scale(R_obs)

    def simulate(params: np.ndarray) -> Dict[str, np.ndarray]:
        model = SEIRModel({"N": N, "beta": float(params[0]), "sigma": float(params[1]),
                           "gamma": float(params[2]), "r": 1.0, "S0": S0, "E0": E0,
                           "I0": I0, "R0": R0, "days": days, "dt": dt, "epsilon": 0.0})
        return model.run_simulation()

    def residual(p: np.ndarray) -> np.ndarray:
        out = simulate(p)
        return np.concatenate([
            (out["E"] - E_obs) / scale_e,
            (out["I"] - I_obs) / scale_i,
            (out["R"] - R_obs) / scale_r,
        ])

    starts = [list(s) for s in itertools.product((0.2, 0.8), (0.1, 0.3), (0.05, 0.2))]
    res = _multistart_least_squares(
        residual, starts, [LOWER_BOUND] * 3, [5.0, 2.0, 2.0]
    )
    out = simulate(res.x)
    result = _assemble(
        ["beta_eff", "sigma", "gamma"], res,
        {"E": out["E"], "I": out["I"], "R": out["R"]},
        {"E": E_obs, "I": I_obs, "R": R_obs},
    )
    result["R0"] = result["params"]["beta_eff"] / result["params"]["gamma"]
    return result


def run_parameter_estimation(processed: Optional[pd.DataFrame], population: float, dt: float = 0.1) -> Dict:
    """Fit all three models to the processed daily S/E/I/R data.

    A failing model is logged and stored as None so the others are still reported.
    """
    if processed is None or processed.empty:
        raise ValueError("processed data is empty; cannot estimate parameters")
    observed = {key: processed[key].to_numpy(dtype=float) for key in ("S", "E", "I", "R")}
    estimation: Dict = {
        "population": float(population),
        "time": np.arange(len(processed), dtype=float),
        "observed": observed,
    }
    for name, func in (
        ("SI", lambda: fit_si(observed["I"], population, dt)),
        ("SIR", lambda: fit_sir(observed["I"], observed["R"], population, dt)),
        ("SEIR", lambda: fit_seir(observed["E"], observed["I"], observed["R"], population, dt)),
    ):
        try:
            estimation[name] = func()
            logger.info("%s parameters estimated: %s", name, estimation[name]["params"])
        except Exception as exc:  # keep the other models available
            logger.error("%s parameter estimation failed: %s", name, exc)
            estimation[name] = None
    return estimation


def summarize_estimation(estimation: Dict) -> List[str]:
    """Human-readable lines describing the parameter estimates and fit quality."""
    lines: List[str] = []
    for name in ("SI", "SIR", "SEIR"):
        block = estimation.get(name)
        if block is None:
            lines.append(f"{name}: estimation unavailable")
            continue
        lines.append(f"{name} model:")
        for param, value in block["params"].items():
            se = block["std_errors"][param]
            lo, hi = block["ci95"][param]
            lines.append(
                f"  {param} = {value:.6g} (std. error {se:.3g}, 95% CI [{lo:.4g}, {hi:.4g}])"
            )
        if "R0" in block:
            lines.append(f"  basic reproduction number R0 = {block['R0']:.4g}")
        for series, m in block["metrics"].items():
            lines.append(
                f"  fit on {series}: MSE={m['mse']:.4g}, MAE={m['mae']:.4g}, "
                f"RMSE={m['rmse']:.4g}, R2={m['r2']:.4f}"
            )
    return lines


def write_estimation_report(estimation: Dict, path) -> List[str]:
    """Write output/results/parameter_estimation.txt and return the summary lines."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Parameter estimation results (Hubei Province COVID-19 data)",
        f"Population N = {estimation['population']:.0f}",
        f"Observation days = {len(estimation['time'])}",
        "Note: standard errors are approximate (Gauss-Newton covariance).",
        "",
    ]
    summary = summarize_estimation(estimation)
    lines.extend(summary)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    logger.info("parameter estimation report written to %s", path)
    return summary
