"""Parameter estimation for the SI, SIR and SEIR models fitted to observed data.

Each model is fitted by nonlinear least squares (scipy.optimize.least_squares)
from several starting points; the best fit (lowest cost) is kept. Standard
errors come from the Jacobian at the solution.
"""

import logging
import math

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)

_PENALTY = 1e6
_SI_STARTS = ([0.05], [0.2], [0.5])
_SIR_STARTS = ([0.1, 0.05], [0.3, 0.1], [0.6, 0.2])
_SEIR_STARTS = ([0.3, 0.1, 0.1], [0.6, 0.2, 0.2], [1.0, 0.3, 0.1])


# ---------------------------------------------------------------------------
# ODE solutions
# ---------------------------------------------------------------------------
def _integrate(rhs, y0, t):
    """Integrate an ODE on the time points ``t``; returns array (n_states, len(t)) or None."""
    try:
        sol = solve_ivp(rhs, (t[0], t[-1]), y0, t_eval=t, method="LSODA", rtol=1e-6, atol=1e-8)
    except Exception as exc:  # numerical failure for extreme parameters
        logger.debug("integration failed: %s", exc)
        return None
    if not sol.success or sol.y.shape[1] != len(t):
        return None
    return sol.y


def _si_solve(params, N, I0, t):
    beta = params[0]

    def rhs(_time, state):
        infected = state[0]
        return [beta * infected * (N - infected) / N]

    return _integrate(rhs, [I0], t)


def _sir_solve(params, N, I0, R0, t):
    beta, gamma = params

    def rhs(_time, state):
        S, I, _R = state
        new_infections = beta * S * I / N
        return [-new_infections, new_infections - gamma * I, gamma * I]

    return _integrate(rhs, [N - I0 - R0, I0, R0], t)


def _seir_solve(params, N, E0, I0, R0, t):
    beta_eff, sigma, gamma = params

    def rhs(_time, state):
        S, E, I, _R = state
        new_infections = beta_eff * S * I / N
        return [-new_infections,
                new_infections - sigma * E,
                sigma * E - gamma * I,
                gamma * I]

    return _integrate(rhs, [N - E0 - I0 - R0, E0, I0, R0], t)


# ---------------------------------------------------------------------------
# Fitting helpers
# ---------------------------------------------------------------------------
def _multistart(residual, starts, lower, upper):
    """Run least squares from every starting point and keep the best result."""
    best = None
    for x0 in starts:
        try:
            res = least_squares(residual, np.asarray(x0, dtype=float),
                                bounds=(lower, upper), max_nfev=500)
        except (ValueError, FloatingPointError) as exc:
            logger.warning("least squares failed from start %s: %s", x0, exc)
            continue
        if best is None or res.cost < best.cost:
            best = res
    return best


def _standard_errors(res):
    """Approximate standard errors of the parameters from the Jacobian."""
    n_params = len(res.x)
    jac = res.jac
    n_obs = jac.shape[0]
    if n_obs <= n_params:
        return np.full(n_params, np.nan)
    scale = 2.0 * res.cost / (n_obs - n_params)
    try:
        cov = np.linalg.pinv(jac.T @ jac) * scale
    except np.linalg.LinAlgError:
        return np.full(n_params, np.nan)
    return np.sqrt(np.clip(np.diag(cov), 0.0, None))


def _failed_result(name, names, message="fit failed"):
    return {
        "model": name,
        "success": False,
        "message": message,
        "params": {p: math.nan for p in names},
        "std_errors": {p: math.nan for p in names},
        "rmse": math.nan,
        "r0": math.nan,
        "n_fit": 0,
        "prediction": None,
    }


def _summarise(name, names, best, prediction, observed, n_fit):
    """Build the result dictionary shared by all models."""
    if best is None or prediction is None:
        return _failed_result(name, names)
    errors = _standard_errors(best)
    diffs = np.concatenate([
        np.ravel(prediction[key][:n_fit] - observed[key][:n_fit]) for key in prediction
    ])
    rmse = float(np.sqrt(np.mean(diffs ** 2)))
    return {
        "model": name,
        "success": bool(best.success),
        "message": str(best.message),
        "params": {p: float(v) for p, v in zip(names, best.x)},
        "std_errors": {p: float(s) for p, s in zip(names, errors)},
        "rmse": rmse,
        "r0": math.nan,
        "n_fit": int(n_fit),
        "prediction": prediction,
    }


def _window(t, n_fit):
    """Validate the fit window size and return it as an int."""
    n = len(t)
    if n_fit is None:
        return n
    n_fit = int(n_fit)
    if n_fit < 3 or n_fit > n:
        raise ValueError(f"Incorrect fit window n_fit={n_fit}: must be between 3 and {n}")
    return n_fit


# ---------------------------------------------------------------------------
# Public fitting functions
# ---------------------------------------------------------------------------
def fit_si(t, I_obs, N, n_fit=None):
    """Fit the SI model: I' = beta * I * (N - I) / N."""
    t = np.asarray(t, dtype=float)
    I_obs = np.asarray(I_obs, dtype=float)
    n_fit = _window(t, n_fit)
    tf, If = t[:n_fit], I_obs[:n_fit]
    I0 = float(I_obs[0])
    scale = max(float(np.max(np.abs(If))), 1.0)

    def residual(p):
        sol = _si_solve(p, N, I0, tf)
        if sol is None:
            return np.full(len(tf), _PENALTY)
        return (sol[0] - If) / scale

    best = _multistart(residual, _SI_STARTS, [0.0], [10.0])
    full = _si_solve(best.x, N, I0, t) if best is not None else None
    prediction = {"I": full[0]} if full is not None else None
    result = _summarise("SI", ["beta"], best, prediction, {"I": I_obs}, n_fit)
    result["r0"] = math.nan  # no recovery term, R0 is not defined for SI
    return result


def fit_sir(t, I_obs, R_obs, N, n_fit=None):
    """Fit the SIR model (beta, gamma) to active cases I and removed R."""
    t = np.asarray(t, dtype=float)
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    n_fit = _window(t, n_fit)
    tf, If, Rf = t[:n_fit], I_obs[:n_fit], R_obs[:n_fit]
    I0, R0 = float(I_obs[0]), float(R_obs[0])
    scale_I = max(float(np.max(np.abs(If))), 1.0)
    scale_R = max(float(np.max(np.abs(Rf))), 1.0)

    def residual(p):
        sol = _sir_solve(p, N, I0, R0, tf)
        if sol is None:
            return np.full(2 * len(tf), _PENALTY)
        return np.concatenate([(sol[1] - If) / scale_I, (sol[2] - Rf) / scale_R])

    best = _multistart(residual, _SIR_STARTS, [0.0, 0.0], [5.0, 5.0])
    full = _sir_solve(best.x, N, I0, R0, t) if best is not None else None
    prediction = {"I": full[1], "R": full[2]} if full is not None else None
    result = _summarise("SIR", ["beta", "gamma"], best, prediction,
                        {"I": I_obs, "R": R_obs}, n_fit)
    if result["success"] and result["params"]["gamma"] > 0:
        result["r0"] = result["params"]["beta"] / result["params"]["gamma"]
    return result


def fit_seir(t, E_obs, I_obs, R_obs, N, contact_rate, n_fit=None):
    """Fit the SEIR model. The fitted quantity is beta_eff = beta * r.

    The transmission rate beta is reported as beta_eff / contact_rate.
    """
    if contact_rate <= 0:
        raise ValueError(f"Invalid contact rate r={contact_rate}: must be greater than 0")
    t = np.asarray(t, dtype=float)
    E_obs = np.asarray(E_obs, dtype=float)
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    n_fit = _window(t, n_fit)
    tf = t[:n_fit]
    Ef, If, Rf = E_obs[:n_fit], I_obs[:n_fit], R_obs[:n_fit]
    E0, I0, R0 = float(E_obs[0]), float(I_obs[0]), float(R_obs[0])
    scale_E = max(float(np.max(np.abs(Ef))), 1.0)
    scale_I = max(float(np.max(np.abs(If))), 1.0)
    scale_R = max(float(np.max(np.abs(Rf))), 1.0)

    def residual(p):
        sol = _seir_solve(p, N, E0, I0, R0, tf)
        if sol is None:
            return np.full(3 * len(tf), _PENALTY)
        return np.concatenate([(sol[1] - Ef) / scale_E,
                               (sol[2] - If) / scale_I,
                               (sol[3] - Rf) / scale_R])

    best = _multistart(residual, _SEIR_STARTS, [0.0, 0.0, 0.0], [10.0, 5.0, 5.0])
    full = _seir_solve(best.x, N, E0, I0, R0, t) if best is not None else None
    prediction = ({"E": full[1], "I": full[2], "R": full[3]} if full is not None else None)
    result = _summarise("SEIR", ["beta_eff", "sigma", "gamma"], best, prediction,
                        {"E": E_obs, "I": I_obs, "R": R_obs}, n_fit)
    if result["success"]:
        beta_eff = result["params"]["beta_eff"]
        result["params"]["beta"] = beta_eff / contact_rate
        result["std_errors"]["beta"] = result["std_errors"]["beta_eff"] / contact_rate
        if result["params"]["gamma"] > 0:
            result["r0"] = beta_eff / result["params"]["gamma"]
    return result


def fit_all_models(t, observed, N, contact_rate=20.0, n_fit=None):
    """Fit SI, SIR and SEIR to observed data.

    Parameters
    ----------
    t : array-like
        Day index of each observation.
    observed : dict
        Keys "E", "I", "R" with observed arrays (E may be None to skip SEIR).
    N : float
        Population.
    contact_rate : float
        Contact rate r used to split beta_eff in the SEIR fit.
    n_fit : int or None
        Number of leading observations used for fitting; predictions are
        always produced over the full horizon.

    Returns a dict with keys "SI", "SIR" and "SEIR".
    """
    t = np.asarray(t, dtype=float)
    n_fit = _window(t, n_fit)
    I_obs = np.asarray(observed["I"], dtype=float)
    R_obs = np.asarray(observed["R"], dtype=float)
    fits = {
        "SI": fit_si(t, I_obs, N, n_fit),
        "SIR": fit_sir(t, I_obs, R_obs, N, n_fit),
    }
    E_obs = observed.get("E")
    if E_obs is not None:
        fits["SEIR"] = fit_seir(t, E_obs, I_obs, R_obs, N, contact_rate, n_fit)
    for name, fit in fits.items():
        fit["n_fit"] = int(n_fit)
        logger.info("%s fit: success=%s params=%s rmse=%.3f",
                    name, fit["success"], fit["params"], fit["rmse"])
    return fits
