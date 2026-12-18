"""Parameter estimation for SI, SIR and SEIR models fitted to observed data."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
from scipy.optimize import least_squares, minimize

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

SUPPORTED_ALGORITHMS = ("least_squares", "nelder-mead")

# Free parameters, bounds and starting values for each fitted model.
# Contact rates are fixed to 1 so the fitted beta is the effective transmission rate.
PARAMETER_SPECS = {
    "SI": {
        "names": ("beta",),
        "lower": (1e-6,),
        "upper": (5.0,),
        "start": (0.2,),
        "observed": ("I",),
    },
    "SIR": {
        "names": ("beta", "gamma"),
        "lower": (1e-6, 1e-6),
        "upper": (5.0, 5.0),
        "start": (0.3, 0.1),
        "observed": ("I", "R"),
    },
    "SEIR": {
        "names": ("beta", "sigma", "gamma"),
        "lower": (1e-6, 1e-3, 1e-6),
        "upper": (5.0, 5.0, 5.0),
        "start": (0.3, 0.2, 0.1),
        "observed": ("E", "I", "R"),
    },
}

PENALTY = 1e6


def initial_conditions(observed: Dict[str, np.ndarray], N: int) -> Dict[str, int]:
    """Derive integer initial compartment counts from the first observed values."""

    def first(key: str) -> float:
        series = observed.get(key)
        return float(series[0]) if series is not None and len(series) else 0.0

    I0 = max(int(round(first("I"))), 1)
    E0 = max(int(round(first("E"))), 0)
    R0 = max(int(round(first("R"))), 0)
    S0 = int(N) - E0 - I0 - R0
    return {"S0": S0, "E0": E0, "I0": I0, "R0": R0}


def simulate_model(model_name: str, params: Dict[str, float], N: int, init: Dict[str, int], days: int) -> Dict[str, np.ndarray]:
    """Simulate a named model with the given parameters.

    Raises ValueError if the parameters are invalid for the model.
    """
    N = int(N)
    if model_name == "SI":
        cfg = {
            "N": N,
            "beta": params["beta"],
            "r": 1.0,
            "S0": N - init["I0"],
            "I0": init["I0"],
            "days": days,
            "dt": 1.0,
        }
        out = SIModel(cfg).run_simulation()
        return {"S": out["S"], "I": out["I"]}
    if model_name == "SIR":
        cfg = {
            "N": N,
            "beta": params["beta"],
            "gamma": params["gamma"],
            "S0": N - init["I0"] - init["R0"],
            "I0": init["I0"],
            "R0": init["R0"],
            "days": days,
            "dt": 1.0,
        }
        out = SIRModel(cfg).run_simulation()
        return {"S": out["S"], "I": out["I"], "R": out["R"]}
    if model_name == "SEIR":
        cfg = {
            "N": N,
            "beta": params["beta"],
            "sigma": params["sigma"],
            "gamma": params["gamma"],
            "r": 1.0,
            "S0": N - init["E0"] - init["I0"] - init["R0"],
            "E0": init["E0"],
            "I0": init["I0"],
            "R0": init["R0"],
            "days": days,
            "dt": 1.0,
        }
        out = SEIRModel(cfg).run_simulation()
        return {"S": out["S"], "E": out["E"], "I": out["I"], "R": out["R"]}
    raise ValueError(f"unknown model name: {model_name!r}")


def _numeric_jacobian(fun, x: np.ndarray, lower: np.ndarray, upper: np.ndarray) -> np.ndarray:
    """Forward-difference Jacobian of ``fun`` at ``x`` respecting the upper bounds."""
    f0 = fun(x)
    jac = np.zeros((len(f0), len(x)))
    for j in range(len(x)):
        step = 1e-6 * max(abs(x[j]), 1e-3)
        xp = x.copy()
        xp[j] = min(x[j] + step, upper[j])
        if xp[j] == x[j]:
            xp[j] = max(x[j] - step, lower[j])
        delta = xp[j] - x[j]
        if delta != 0:
            jac[:, j] = (fun(xp) - f0) / delta
    return jac


def _standard_errors(jac: np.ndarray, residuals: np.ndarray) -> np.ndarray:
    """Asymptotic standard errors from the Gauss-Newton covariance estimate."""
    n_params = jac.shape[1]
    dof = max(len(residuals) - n_params, 1)
    s2 = float(np.sum(residuals ** 2)) / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * s2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n_params, np.nan)


class ParameterEstimator:
    """Fit SI, SIR or SEIR parameters to observed daily series.

    Algorithms: "least_squares" (trust-region reflective, bounded) and
    "nelder-mead" (bounded simplex on the sum of squared residuals).
    """

    def __init__(self, algorithm: str = "least_squares", convergence_tolerance: float = 1e-8):
        if algorithm not in SUPPORTED_ALGORITHMS:
            raise ValueError(f"unsupported algorithm {algorithm!r}; choose from {SUPPORTED_ALGORITHMS}")
        if not convergence_tolerance > 0:
            raise ValueError("convergence_tolerance must be positive")
        self.algorithm = algorithm
        self.convergence_tolerance = float(convergence_tolerance)

    def fit(self, model_name: str, observed: Dict[str, np.ndarray], N: int, n_points: Optional[int] = None) -> dict:
        """Estimate the parameters of ``model_name`` from ``observed``.

        Parameters
        ----------
        model_name : str
            "SI", "SIR" or "SEIR".
        observed : dict
            Mapping of compartment name ("E", "I", "R") to daily values.
        N : int
            Total population.
        n_points : int, optional
            Use only the first ``n_points`` observations (for train/test splits).

        Returns
        -------
        dict
            Fitted parameters with standard errors and relative errors, RMSE per
            observed series, the estimated R0 and convergence information.
        """
        if model_name not in PARAMETER_SPECS:
            raise ValueError(f"unknown model name: {model_name!r}")
        spec = PARAMETER_SPECS[model_name]
        keys = spec["observed"]
        missing = [k for k in keys if k not in observed]
        if missing:
            raise KeyError(f"observed series missing for {model_name}: {missing}")

        available = min(len(observed[k]) for k in keys)
        n = available if n_points is None else int(n_points)
        if n < 3 or n > available:
            raise ValueError(f"need between 3 and {available} observations, got {n}")

        obs = {k: np.asarray(observed[k], dtype=float)[:n] for k in keys}
        if not all(np.all(np.isfinite(v)) for v in obs.values()):
            raise ValueError("observed data contain non-finite values")

        N = int(N)
        days = n - 1
        init = initial_conditions(obs, N)
        scales = {k: max(float(np.max(np.abs(obs[k]))), 1.0) for k in keys}
        names = spec["names"]
        lower = np.array(spec["lower"], dtype=float)
        upper = np.array(spec["upper"], dtype=float)
        x0 = np.array(spec["start"], dtype=float)

        def residuals(x: np.ndarray) -> np.ndarray:
            params = dict(zip(names, x))
            try:
                sim = simulate_model(model_name, params, N, init, days)
            except ValueError as exc:
                logger.debug("candidate rejected: %s", exc)
                return np.full(n * len(keys), PENALTY)
            res = np.concatenate([(sim[k][:n] - obs[k]) / scales[k] for k in keys])
            if not np.all(np.isfinite(res)):
                return np.full(n * len(keys), PENALTY)
            return res

        tol = self.convergence_tolerance
        if self.algorithm == "least_squares":
            result = least_squares(
                residuals,
                x0,
                bounds=(lower, upper),
                method="trf",
                x_scale="jac",
                xtol=tol,
                ftol=tol,
                gtol=tol,
                max_nfev=500,
            )
            x = np.clip(result.x, lower, upper)
            success = bool(result.success)
            jac = result.jac
            cost = float(result.cost)
        else:
            result = minimize(
                lambda p: float(np.sum(residuals(p) ** 2)),
                x0,
                method="Nelder-Mead",
                bounds=list(zip(lower, upper)),
                options={"xatol": tol, "fatol": tol, "maxfev": 5000, "maxiter": 5000},
            )
            x = np.clip(result.x, lower, upper)
            success = bool(result.success)
            jac = _numeric_jacobian(residuals, x, lower, upper)
            cost = 0.5 * float(np.sum(residuals(x) ** 2))

        final_residuals = residuals(x)
        std_errors = _standard_errors(jac, final_residuals)

        final_sim = simulate_model(model_name, dict(zip(names, x)), N, init, days)
        rmse = {
            k: float(np.sqrt(np.mean((final_sim[k][:n] - obs[k]) ** 2))) for k in keys
        }
        parameters = {}
        for i, name in enumerate(names):
            value = float(x[i])
            se = float(std_errors[i])
            relative = se / abs(value) if value != 0 and np.isfinite(se) else float("nan")
            parameters[name] = {"fitted": value, "std_error": se, "relative_error": relative}

        r0_estimate = None
        if model_name == "SIR":
            r0_estimate = parameters["beta"]["fitted"] / parameters["gamma"]["fitted"]
        elif model_name == "SEIR":
            r0_estimate = parameters["beta"]["fitted"] / parameters["gamma"]["fitted"]

        return {
            "model": model_name,
            "algorithm": self.algorithm,
            "tolerance": tol,
            "success": success,
            "cost": cost,
            "n_points": n,
            "initial_conditions": init,
            "parameters": parameters,
            "rmse": rmse,
            "R0": r0_estimate,
        }


def write_estimation_report(fits: List[dict], path) -> Path:
    """Write fitted parameters, standard errors and RMSE to a text file."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Parameter estimation results",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        "error = asymptotic standard error of the fitted value; relative_error = error / |value|",
        "",
    ]
    for fit in fits:
        lines.append(f"Model: {fit['model']}")
        lines.append(f"  algorithm: {fit['algorithm']}  tolerance: {fit['tolerance']:g}")
        lines.append(f"  success: {fit['success']}  cost: {fit['cost']:.6g}  points: {fit['n_points']}")
        lines.append(f"  initial conditions: {fit['initial_conditions']}")
        for name, values in fit["parameters"].items():
            lines.append(
                f"  {name}: fitted={values['fitted']:.6g}  error={values['std_error']:.6g}  "
                f"relative_error={values['relative_error']:.4g}"
            )
        for key, value in fit["rmse"].items():
            lines.append(f"  RMSE({key})={value:.4f}")
        if fit["R0"] is not None:
            lines.append(f"  estimated R0 = beta/gamma = {fit['R0']:.4f}")
        lines.append("")
    target.write_text("\n".join(lines), encoding="utf-8")
    return target
