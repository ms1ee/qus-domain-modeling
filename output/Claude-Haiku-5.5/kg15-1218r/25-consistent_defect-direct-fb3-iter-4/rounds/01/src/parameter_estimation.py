"""Parameter estimation for the SIR and SEIR models using observed data.

Least-squares fitting (scipy.optimize.least_squares) with several starting
points to reduce the risk of convergence to poor local minima. Standard
errors come from the Jacobian at the solution.
"""

import logging

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)

PENALTY = 1e3  # residual value used when the ODE solver fails


def _sir_rhs(n_pop, beta, gamma):
    """Return the SIR right-hand side for solve_ivp."""
    def rhs(_t, y):
        s, i, _r = y
        new = beta * s * i / n_pop
        return [-new, new - gamma * i, gamma * i]
    return rhs


def _seir_rhs(n_pop, beta, sigma, gamma):
    """Return the SEIR right-hand side for solve_ivp."""
    def rhs(_t, y):
        s, e, i, _r = y
        new = beta * s * i / n_pop
        return [-new, new - sigma * e, sigma * e - gamma * i, gamma * i]
    return rhs


def _integrate(rhs, y0, n_points):
    """Integrate daily; returns array (n_points, n_states) or None."""
    if n_points < 2:
        return None
    t_eval = np.arange(n_points, dtype=float)
    try:
        sol = solve_ivp(rhs, (0.0, n_points - 1.0), y0, t_eval=t_eval,
                        method="LSODA", rtol=1e-6, atol=1e-6)
    except (ValueError, FloatingPointError) as exc:
        logger.warning("ODE integration failed: %s", exc)
        return None
    if not sol.success or sol.y.shape[1] != n_points:
        return None
    return sol.y.T


def _multi_start_fit(residual_fn, starts, lower, upper):
    """Run least squares from each start; return the best result object."""
    best = None
    for x0 in starts:
        try:
            res = least_squares(residual_fn, np.asarray(x0, dtype=float),
                                bounds=(lower, upper), method="trf")
        except (ValueError, np.linalg.LinAlgError) as exc:
            logger.warning("Fit from start %s failed: %s", x0, exc)
            continue
        if best is None or res.cost < best.cost:
            best = res
    if best is None:
        raise RuntimeError("parameter estimation failed for every start point")
    return best


def _standard_errors(result, n_params):
    """Approximate standard errors from the Jacobian of the solution."""
    jac = result.jac
    dof = max(len(result.fun) - n_params, 1)
    sigma2 = float(np.sum(result.fun ** 2)) / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * sigma2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n_params, np.nan)


def _prepare_observations(i_obs, r_obs):
    """Convert observed arrays to float arrays and validate their length."""
    i_arr = np.asarray(i_obs, dtype=float)
    r_arr = np.asarray(r_obs, dtype=float)
    if i_arr.size != r_arr.size:
        raise ValueError("I and R observations must have the same length")
    if i_arr.size < 5:
        raise ValueError("at least 5 observations are required for fitting")
    if np.any(~np.isfinite(i_arr)) or np.any(~np.isfinite(r_arr)):
        raise ValueError("observations contain non-finite values")
    return i_arr, r_arr


def fit_sir(i_obs, r_obs, n_pop):
    """Estimate beta and gamma of the SIR model from I(t) and R(t) data.

    Initial conditions: I0 and R0 are the first observations, S0 = N - I0 - R0.
    Returns a dict with keys model, beta, gamma, beta_se, gamma_se, R0,
    rmse_I, rmse_R, success, cost, n_points and predicted_I.
    """
    i_arr, r_arr = _prepare_observations(i_obs, r_obs)
    n = i_arr.size
    i0, r0 = i_arr[0], r_arr[0]
    s0 = n_pop - i0 - r0
    y0 = [s0, i0, r0]
    scale_i = max(float(np.max(np.abs(i_arr))), 1.0)
    scale_r = max(float(np.max(np.abs(r_arr))), 1.0)

    def residuals(params):
        beta, gamma = params
        sim = _integrate(_sir_rhs(n_pop, beta, gamma), y0, n)
        if sim is None:
            return np.full(2 * n, PENALTY)
        return np.concatenate([(sim[:, 1] - i_arr) / scale_i,
                               (sim[:, 2] - r_arr) / scale_r])

    starts = [(b, g) for b in (0.05, 0.2, 0.5, 1.0)
              for g in (0.02, 0.1, 0.3)]
    result = _multi_start_fit(residuals, starts, [1e-6, 1e-6], [5.0, 5.0])
    beta, gamma = result.x
    se = _standard_errors(result, 2)
    sim = _integrate(_sir_rhs(n_pop, beta, gamma), y0, n)
    if sim is None:
        raise RuntimeError("final SIR simulation failed")
    return {
        "model": "SIR",
        "beta": float(beta),
        "gamma": float(gamma),
        "beta_se": float(se[0]),
        "gamma_se": float(se[1]),
        "R0": float(beta / gamma) if gamma > 0 else float("inf"),
        "rmse_I": float(np.sqrt(np.mean((sim[:, 1] - i_arr) ** 2))),
        "rmse_R": float(np.sqrt(np.mean((sim[:, 2] - r_arr) ** 2))),
        "success": bool(result.success),
        "cost": float(result.cost),
        "n_points": int(n),
        "predicted_I": sim[:, 1],
    }


def fit_seir(i_obs, r_obs, n_pop, e0=0.0):
    """Estimate beta_eff (= beta * r), sigma and gamma of the SEIR model.

    The exposed compartment is not observed directly, so it is simulated from
    the initial value ``e0``. Returns a dict with keys model, beta_eff,
    sigma, gamma, their standard errors, R0 (= beta_eff / gamma), rmse_I,
    rmse_R, success, cost, n_points and predicted_I.
    """
    i_arr, r_arr = _prepare_observations(i_obs, r_obs)
    n = i_arr.size
    i0, r0 = i_arr[0], r_arr[0]
    s0 = n_pop - e0 - i0 - r0
    if s0 < 0:
        raise ValueError("initial conditions exceed the population")
    y0 = [s0, e0, i0, r0]
    scale_i = max(float(np.max(np.abs(i_arr))), 1.0)
    scale_r = max(float(np.max(np.abs(r_arr))), 1.0)

    def residuals(params):
        beta_eff, sigma, gamma = params
        sim = _integrate(_seir_rhs(n_pop, beta_eff, sigma, gamma), y0, n)
        if sim is None:
            return np.full(2 * n, PENALTY)
        return np.concatenate([(sim[:, 2] - i_arr) / scale_i,
                               (sim[:, 3] - r_arr) / scale_r])

    starts = [(b, s, g) for b in (0.3, 1.0, 3.0)
              for s in (0.1, 0.3) for g in (0.05, 0.2)]
    result = _multi_start_fit(residuals, starts,
                              [1e-6, 1e-3, 1e-6], [20.0, 5.0, 5.0])
    beta_eff, sigma, gamma = result.x
    se = _standard_errors(result, 3)
    sim = _integrate(_seir_rhs(n_pop, beta_eff, sigma, gamma), y0, n)
    if sim is None:
        raise RuntimeError("final SEIR simulation failed")
    return {
        "model": "SEIR",
        "beta_eff": float(beta_eff),
        "sigma": float(sigma),
        "gamma": float(gamma),
        "beta_eff_se": float(se[0]),
        "sigma_se": float(se[1]),
        "gamma_se": float(se[2]),
        "R0": float(beta_eff / gamma) if gamma > 0 else float("inf"),
        "rmse_I": float(np.sqrt(np.mean((sim[:, 2] - i_arr) ** 2))),
        "rmse_R": float(np.sqrt(np.mean((sim[:, 3] - r_arr) ** 2))),
        "success": bool(result.success),
        "cost": float(result.cost),
        "n_points": int(n),
        "predicted_I": sim[:, 2],
    }


def write_estimation_report(sir_fit, seir_fit, path):
    """Write the parameter estimation results to a text file."""
    lines = ["Parameter estimation results",
             "=" * 40,
             "Data: Hubei Province daily compartments (fitted on I and R)", ""]
    if sir_fit is not None:
        lines += [
            "Model: SIR",
            f"  beta  = {sir_fit['beta']:.6f} (std. error "
            f"{sir_fit['beta_se']:.6f})",
            f"  gamma = {sir_fit['gamma']:.6f} (std. error "
            f"{sir_fit['gamma_se']:.6f})",
            f"  R0 = beta/gamma = {sir_fit['R0']:.4f}",
            f"  RMSE(I) = {sir_fit['rmse_I']:.4f}, "
            f"RMSE(R) = {sir_fit['rmse_R']:.4f}",
            f"  optimizer success = {sir_fit['success']}, "
            f"cost = {sir_fit['cost']:.6g}", ""]
    if seir_fit is not None:
        lines += [
            "Model: SEIR",
            f"  beta*r = {seir_fit['beta_eff']:.6f} (std. error "
            f"{seir_fit['beta_eff_se']:.6f})",
            f"  sigma  = {seir_fit['sigma']:.6f} (std. error "
            f"{seir_fit['sigma_se']:.6f})",
            f"  gamma  = {seir_fit['gamma']:.6f} (std. error "
            f"{seir_fit['gamma_se']:.6f})",
            f"  R0 = beta*r/gamma = {seir_fit['R0']:.4f}",
            f"  RMSE(I) = {seir_fit['rmse_I']:.4f}, "
            f"RMSE(R) = {seir_fit['rmse_R']:.4f}",
            f"  optimizer success = {seir_fit['success']}, "
            f"cost = {seir_fit['cost']:.6g}", ""]
    lines.append("Standard errors are approximations from the Jacobian of "
                 "the scaled residuals.")
    try:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
        return True
    except OSError as exc:
        logger.error("Could not write %s: %s", path, exc)
        return False
