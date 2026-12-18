"""Parameter estimation for SI, SIR and SEIR models fitted to observed data.

Fitting is performed on population fractions with scipy's bounded
least-squares (trust-region reflective). Several starting points are tried
and the best fit is kept. Standard errors come from the Jacobian at the
optimum.
"""

import logging

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)

PENALTY = 1e3


def _solve(rhs, y0, t):
    """Integrate an ODE on the time grid ``t``; returns None on failure."""
    try:
        sol = solve_ivp(rhs, (float(t[0]), float(t[-1])), y0, t_eval=t,
                        method="LSODA", rtol=1e-6, atol=1e-10)
    except Exception:  # numerical failures are handled by the caller
        return None
    if not sol.success or sol.y.shape[1] != len(t):
        return None
    return sol.y


def _multistart_fit(residual, starts, lower, upper):
    """Run least squares from several starting points and keep the best."""
    best = None
    for x0 in starts:
        try:
            res = least_squares(residual, x0, bounds=(lower, upper), max_nfev=500)
        except (ValueError, np.linalg.LinAlgError) as exc:
            logger.warning("least squares start %s failed: %s", x0, exc)
            continue
        if best is None or res.cost < best.cost:
            best = res
    if best is None:
        raise RuntimeError("parameter fitting did not converge from any start")
    return best


def _standard_errors(res, n_params):
    """Standard errors from J^T J and the residual variance."""
    jac = res.jac
    dof = max(len(res.fun) - n_params, 1)
    s2 = 2.0 * res.cost / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * s2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n_params, np.nan)


def _rmse(a, b):
    """Root mean squared error between two arrays."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    return float(np.sqrt(np.mean((a - b) ** 2)))


def _prepare_time(time):
    t = np.asarray(time, dtype=float)
    if t.size < 3:
        raise ValueError("at least three observations are required for fitting")
    return t - t[0]


# ----------------------------------------------------------------- SI model
def _si_traj(k, t, i0):
    def rhs(_, y):
        i = y[0]
        return [k * i * (1.0 - i)]
    return _solve(rhs, [i0], t)


def fit_si(time, I_obs, N):
    """Fit k = beta*r of the SI model to active infections I(t)."""
    t = _prepare_time(time)
    i_obs = np.asarray(I_obs, dtype=float) / N
    i0 = max(i_obs[0], 1.0 / N)

    def residual(p):
        y = _si_traj(p[0], t, i0)
        if y is None:
            return np.full(len(t), PENALTY)
        return y[0] - i_obs

    res = _multistart_fit(residual, [[0.1], [0.3], [0.6], [1.0]], [0.0], [10.0])
    y = _si_traj(res.x[0], t, i0)
    if y is None:
        raise RuntimeError("SI fit: final integration failed")
    se = _standard_errors(res, 1)
    return {
        "model": "SI",
        "params": {"k(beta*r)": float(res.x[0])},
        "std_errors": {"k(beta*r)": float(se[0])},
        "derived": {},
        "predictions": {"S": (1.0 - y[0]) * N, "I": y[0] * N},
        "rmse_I": _rmse(y[0] * N, I_obs),
        "cost": float(res.cost),
    }


# ----------------------------------------------------------------- SIR model
def _sir_traj(params, t, s0, i0, r0):
    beta, gamma = params

    def rhs(_, y):
        s, i, _r = y
        new = beta * s * i
        return [-new, new - gamma * i, gamma * i]

    return _solve(rhs, [s0, i0, r0], t)


def fit_sir(time, I_obs, R_obs, N):
    """Fit beta and gamma of the SIR model to I(t) and R(t)."""
    t = _prepare_time(time)
    i_obs = np.asarray(I_obs, dtype=float) / N
    r_obs = np.asarray(R_obs, dtype=float) / N
    i0 = max(i_obs[0], 1.0 / N)
    r0 = max(r_obs[0], 0.0)
    s0 = 1.0 - i0 - r0

    def residual(p):
        y = _sir_traj(p, t, s0, i0, r0)
        if y is None:
            return np.full(2 * len(t), PENALTY)
        return np.concatenate([y[1] - i_obs, y[2] - r_obs])

    starts = [[b, g] for b in (0.1, 0.3, 0.6) for g in (0.02, 0.1, 0.3)]
    res = _multistart_fit(residual, starts, [0.0, 0.0], [5.0, 5.0])
    y = _sir_traj(res.x, t, s0, i0, r0)
    if y is None:
        raise RuntimeError("SIR fit: final integration failed")
    beta, gamma = float(res.x[0]), float(res.x[1])
    se = _standard_errors(res, 2)
    return {
        "model": "SIR",
        "params": {"beta": beta, "gamma": gamma},
        "std_errors": {"beta": float(se[0]), "gamma": float(se[1])},
        "derived": {"R0": beta / gamma if gamma > 0 else float("inf")},
        "predictions": {"S": y[0] * N, "I": y[1] * N, "R": y[2] * N},
        "rmse_I": _rmse(y[1] * N, I_obs),
        "cost": float(res.cost),
    }


# ---------------------------------------------------------------- SEIR model
def _seir_traj(params, t, s0, e0, i0, r0):
    beta, sigma, gamma = params

    def rhs(_, y):
        s, e, i, _r = y
        new = beta * s * i
        return [-new, new - sigma * e, sigma * e - gamma * i, gamma * i]

    return _solve(rhs, [s0, e0, i0, r0], t)


def fit_seir(time, E_obs, I_obs, R_obs, N):
    """Fit beta_eff (= beta*r), sigma and gamma of the SEIR model."""
    t = _prepare_time(time)
    e_obs = np.asarray(E_obs, dtype=float) / N
    i_obs = np.asarray(I_obs, dtype=float) / N
    r_obs = np.asarray(R_obs, dtype=float) / N
    e0 = max(e_obs[0], 0.0)
    i0 = max(i_obs[0], 1.0 / N)
    r0 = max(r_obs[0], 0.0)
    s0 = 1.0 - e0 - i0 - r0

    def residual(p):
        y = _seir_traj(p, t, s0, e0, i0, r0)
        if y is None:
            return np.full(3 * len(t), PENALTY)
        return np.concatenate([y[1] - e_obs, y[2] - i_obs, y[3] - r_obs])

    starts = [[b, s, g] for b in (0.2, 0.6) for s in (0.1, 0.4) for g in (0.05, 0.2)]
    res = _multistart_fit(residual, starts, [0.0, 0.01, 0.0], [5.0, 2.0, 2.0])
    y = _seir_traj(res.x, t, s0, e0, i0, r0)
    if y is None:
        raise RuntimeError("SEIR fit: final integration failed")
    beta, sigma, gamma = (float(v) for v in res.x)
    se = _standard_errors(res, 3)
    return {
        "model": "SEIR",
        "params": {"beta_eff(beta*r)": beta, "sigma": sigma, "gamma": gamma},
        "std_errors": {"beta_eff(beta*r)": float(se[0]), "sigma": float(se[1]),
                       "gamma": float(se[2])},
        "derived": {"R0": beta / gamma if gamma > 0 else float("inf")},
        "predictions": {"S": y[0] * N, "E": y[1] * N, "I": y[2] * N, "R": y[3] * N},
        "rmse_I": _rmse(y[2] * N, I_obs),
        "cost": float(res.cost),
    }


def estimate_all(time, E_obs, I_obs, R_obs, N):
    """Fit SI, SIR and SEIR; failures are recorded instead of raised."""
    results = {}
    for name, func in (
        ("SI", lambda: fit_si(time, I_obs, N)),
        ("SIR", lambda: fit_sir(time, I_obs, R_obs, N)),
        ("SEIR", lambda: fit_seir(time, E_obs, I_obs, R_obs, N)),
    ):
        try:
            results[name] = func()
            logger.info("%s fit: %s", name, results[name]["params"])
        except (RuntimeError, ValueError) as exc:
            logger.error("%s parameter estimation failed: %s", name, exc)
            results[name] = {"model": name, "error": str(exc)}
    return results


def write_estimation_report(results, path, info=None):
    """Write fitted values, standard errors and fit errors to a text file."""
    from utils import write_text

    lines = ["Parameter estimation results", "=" * 40]
    for key, value in (info or {}).items():
        lines.append(f"{key}: {value}")
    for name, res in results.items():
        lines.append("")
        lines.append(f"Model: {name}")
        if "error" in res:
            lines.append(f"  status: FAILED ({res['error']})")
            continue
        lines.append("  status: OK")
        for p, v in res["params"].items():
            se = res["std_errors"].get(p, float("nan"))
            rel = abs(se / v) * 100 if v not in (0, 0.0) and np.isfinite(se) else float("nan")
            lines.append(f"  {p} = {v:.6g} (std error {se:.3g}, relative error {rel:.2f}%)")
        for d, v in res["derived"].items():
            lines.append(f"  {d} = {v:.6g}")
        lines.append(f"  RMSE of I (persons) = {res['rmse_I']:.4f}")
        lines.append(f"  least-squares cost = {res['cost']:.6g}")
    write_text(path, "\n".join(lines) + "\n")
    return path
