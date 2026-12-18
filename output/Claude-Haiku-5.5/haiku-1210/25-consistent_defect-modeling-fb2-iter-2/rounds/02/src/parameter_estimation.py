"""Parameter estimation for the SIR and SEIR models (PRD 2.2).

Two algorithms are run for each model: a bounded trust-region least-squares
fit (scipy.optimize.least_squares) and a Nelder-Mead simplex search
(scipy.optimize.minimize). The lowest-cost solution is kept. Standard errors
come from the Gauss-Newton covariance approximation with finite-difference
Jacobians.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares, minimize

logger = logging.getLogger(__name__)

PENALTY = 1e3


@dataclass
class EstimationAlgorithm:
    """Name and convergence tolerance of an optimisation algorithm."""

    name: str
    convergence_tolerance: float = 1e-8


@dataclass
class ParameterEstimate:
    """A fitted parameter with its standard error."""

    parameter_name: str
    estimated_value: float
    estimation_error: float
    relative_error_percent: float = float("nan")


def default_algorithms(tolerance: float = 1e-8) -> list:
    """Return the algorithms used for every fit."""
    return [EstimationAlgorithm("least_squares", tolerance),
            EstimationAlgorithm("nelder_mead", tolerance)]


# ---------------------------------------------------------------- model ODEs
def sir_rhs(beta: float, gamma: float, population: float):
    """SIR right-hand side for solve_ivp."""
    def rhs(_t, y):
        S, I, _R = y
        new_infections = beta * S * I / population
        return [-new_infections, new_infections - gamma * I, gamma * I]
    return rhs


def seir_rhs(beta: float, sigma: float, gamma: float, r: float, population: float):
    """SEIR right-hand side for solve_ivp (infection force beta * r * I / N)."""
    def rhs(_t, y):
        S, E, I, _R = y
        force = beta * r * I / population
        return [-force * S, force * S - sigma * E, sigma * E - gamma * I, gamma * I]
    return rhs


def _solve(rhs, y0, t_eval):
    """Integrate with LSODA; return the solution array or None on failure."""
    try:
        sol = solve_ivp(rhs, (t_eval[0], t_eval[-1]), y0, t_eval=t_eval,
                        method="LSODA", rtol=1e-6, atol=1e-6)
    except Exception:  # numerical failure for extreme parameters
        return None
    if not sol.success or sol.y.shape[1] != len(t_eval):
        return None
    return sol.y


def predict_sir(params, population, initial: dict, t) -> dict | None:
    """Predict S, I, R for parameters (beta, gamma)."""
    beta, gamma = float(params[0]), float(params[1])
    y = _solve(sir_rhs(beta, gamma, population),
               [initial["S"], initial["I"], initial["R"]], t)
    if y is None:
        return None
    return {"S": y[0], "I": y[1], "R": y[2]}


def predict_seir(params, population, r: float, initial: dict, t) -> dict | None:
    """Predict S, E, I, R for parameters (beta, sigma, gamma); r is fixed."""
    beta, sigma, gamma = float(params[0]), float(params[1]), float(params[2])
    y = _solve(seir_rhs(beta, sigma, gamma, r, population),
               [initial["S"], initial["E"], initial["I"], initial["R"]], t)
    if y is None:
        return None
    return {"S": y[0], "E": y[1], "I": y[2], "R": y[3]}


# ------------------------------------------------------------- fitting utils
def _prepare(daily, population: float):
    """Extract time axis, observations and initial conditions from daily states."""
    t = np.arange(len(daily), dtype=float)
    observed = {key: daily[key].to_numpy(dtype=float) for key in ("S", "E", "I", "R")}
    initial = {
        "E": max(float(observed["E"][0]), 0.0),
        "I": max(float(observed["I"][0]), 1.0),
        "R": max(float(observed["R"][0]), 0.0),
    }
    initial["S"] = population - initial["E"] - initial["I"] - initial["R"]
    return t, observed, initial


def _make_residuals(predict, observed: dict):
    """Build the residual vector (normalised I and R misfit)."""
    scale_i = max(float(np.max(observed["I"])), 1.0)
    scale_r = max(float(np.max(observed["R"])), 1.0)
    n = len(observed["I"])

    def residuals(params):
        pred = predict(params)
        if pred is None:
            return np.full(2 * n, PENALTY)
        vec = np.concatenate([(pred["I"] - observed["I"]) / scale_i,
                              (pred["R"] - observed["R"]) / scale_r])
        return np.nan_to_num(vec, nan=PENALTY, posinf=PENALTY, neginf=-PENALTY)
    return residuals


def _fit(residual_fn, x0, lower, upper, algorithms) -> dict:
    """Run every algorithm and return the best candidate (lowest SSE)."""
    best = None
    x0 = np.clip(np.asarray(x0, dtype=float), np.asarray(lower) * 1.0001,
                 np.asarray(upper) * 0.9999)
    lower = np.asarray(lower, dtype=float)
    upper = np.asarray(upper, dtype=float)
    for algo in algorithms:
        tol = algo.convergence_tolerance
        try:
            if algo.name == "least_squares":
                res = least_squares(residual_fn, x0, bounds=(lower, upper), method="trf",
                                    xtol=tol, ftol=tol, gtol=tol, max_nfev=2000)
                x = np.asarray(res.x, dtype=float)
                success = bool(res.success)
            elif algo.name == "nelder_mead":
                res = minimize(lambda p: float(np.sum(residual_fn(np.clip(p, lower, upper)) ** 2)),
                               x0, method="Nelder-Mead",
                               options={"xatol": tol, "fatol": tol, "maxiter": 4000})
                x = np.clip(np.asarray(res.x, dtype=float), lower, upper)
                success = bool(res.success)
            else:
                logger.warning("unknown estimation algorithm %s", algo.name)
                continue
        except Exception as exc:
            logger.warning("algorithm %s failed: %s", algo.name, exc)
            continue
        cost = float(np.sum(residual_fn(x) ** 2))
        candidate = {"algorithm": algo.name, "x": x, "cost": cost, "success": success}
        if best is None or cost < best["cost"]:
            best = candidate
    if best is None:
        raise RuntimeError("all parameter estimation algorithms failed")
    return best


def _standard_errors(residual_fn, x: np.ndarray) -> np.ndarray:
    """Standard errors from J^T J (finite-difference Jacobian)."""
    base = residual_fn(x)
    n, p = base.size, x.size
    jac = np.zeros((n, p))
    for j in range(p):
        h = 1e-6 * max(abs(x[j]), 1e-3)
        xp = x.copy()
        xm = x.copy()
        xp[j] += h
        xm[j] -= h
        jac[:, j] = (residual_fn(xp) - residual_fn(xm)) / (2.0 * h)
    dof = max(n - p, 1)
    sigma2 = float(np.sum(base ** 2)) / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * sigma2
        return np.sqrt(np.abs(np.diag(cov)))
    except np.linalg.LinAlgError:
        return np.full(p, np.nan)


def _rmse(a, b) -> float:
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    return float(np.sqrt(np.mean((a - b) ** 2)))


def _assemble(model: str, names, best, errors, t, observed, predicted) -> dict:
    """Build the result dictionary shared by all models."""
    estimates = []
    values = {}
    for name, value, error in zip(names, best["x"], errors):
        rel = abs(error / value) * 100.0 if value != 0 and np.isfinite(error) else float("nan")
        estimates.append(ParameterEstimate(name, float(value), float(error), float(rel)))
        values[name] = float(value)
    rmse = {}
    if predicted:
        for key in ("I", "R"):
            rmse[key] = _rmse(predicted[key], observed[key])
    return {
        "model": model,
        "algorithm": best["algorithm"],
        "success": best["success"],
        "cost": best["cost"],
        "parameters": estimates,
        "values": values,
        "t": t,
        "observed": {"I": observed["I"], "R": observed["R"]},
        "predicted": {"I": predicted["I"], "R": predicted["R"]} if predicted else {},
        "rmse": rmse,
    }


# ------------------------------------------------------------- public API
def estimate_sir(daily, population: float, algorithms=None) -> dict:
    """Fit beta and gamma of the SIR model to the derived daily data."""
    algorithms = algorithms or default_algorithms()
    t, observed, initial = _prepare(daily, population)

    def predict(p):
        return predict_sir(p, population, initial, t)

    residuals = _make_residuals(predict, observed)
    best = _fit(residuals, [0.3, 0.1], [1e-6, 1e-6], [5.0, 5.0], algorithms)
    errors = _standard_errors(residuals, best["x"])
    predicted = predict(best["x"])
    return _assemble("SIR", ["beta", "gamma"], best, errors, t, observed, predicted)


def estimate_seir(daily, population: float, r: float = 20.0, algorithms=None) -> dict:
    """Fit beta, sigma and gamma of the SEIR model (contact rate r is fixed)."""
    algorithms = algorithms or default_algorithms()
    t, observed, initial = _prepare(daily, population)

    def predict(p):
        return predict_seir(p, population, r, initial, t)

    residuals = _make_residuals(predict, observed)
    best = _fit(residuals, [0.02, 0.2, 0.1], [1e-6, 1e-6, 1e-6], [5.0, 5.0, 5.0], algorithms)
    errors = _standard_errors(residuals, best["x"])
    predicted = predict(best["x"])
    return _assemble("SEIR", ["beta", "sigma", "gamma"], best, errors, t, observed, predicted)


def run_estimation(daily, population: float, r: float = 20.0,
                   tolerance: float = 1e-8) -> dict:
    """Fit both SIR and SEIR. Returns {"SIR": result, "SEIR": result}."""
    algorithms = default_algorithms(tolerance)
    return {
        "SIR": estimate_sir(daily, population, algorithms),
        "SEIR": estimate_seir(daily, population, r, algorithms),
    }


def write_parameter_estimation(path, results: dict, population: float, source: str) -> bool:
    """Write fitted values, standard errors, relative errors and fit quality."""
    lines = [
        "Parameter estimation results",
        f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"Data source: {source}",
        f"Population N: {population:,.0f}",
        "Algorithms: scipy least_squares (trf) and Nelder-Mead; best cost kept",
        "Fitting targets: active infected I(t) and removed R(t); r fixed for SEIR",
        "",
    ]
    for name in ("SIR", "SEIR"):
        result = results.get(name)
        if result is None:
            lines.append(f"{name}: estimation not available")
            lines.append("")
            continue
        lines.append(f"{name} model")
        lines.append(f"  algorithm used: {result['algorithm']} "
                     f"(converged: {result['success']}), SSE={result['cost']:.6g}")
        for est in result["parameters"]:
            lines.append(f"  {est.parameter_name} = {est.estimated_value:.6g} "
                         f"+/- {est.estimation_error:.3g} "
                         f"(relative error {est.relative_error_percent:.2f}%)")
        if "beta" in result["values"] and "gamma" in result["values"] \
                and result["values"]["gamma"] > 0:
            lines.append(f"  R0 = beta/gamma = "
                         f"{result['values']['beta'] / result['values']['gamma']:.4f}")
        if result["rmse"]:
            lines.append(f"  RMSE I = {result['rmse']['I']:.2f}, "
                         f"RMSE R = {result['rmse']['R']:.2f}")
        else:
            lines.append("  RMSE: prediction unavailable (integration failed)")
        lines.append("")
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines))
        return True
    except OSError as exc:
        logger.error("could not write %s: %s", path, exc)
        return False
