"""Parameter estimation for the SI, SIR and SEIR models fitted to real data.

Least-squares fitting (trust-region reflective) is run from several starting
points and the best solution is kept. Standard errors come from the Jacobian
at the optimum.
"""

import logging
import math

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

from file_utils import write_lines

logger = logging.getLogger(__name__)


def _si_rhs(y, t, beta_eff, n_pop):
    s, i = y
    flow = beta_eff * s * i / n_pop
    return [-flow, flow]


def _sir_rhs(y, t, beta, gamma, n_pop):
    s, i, r = y
    flow = beta * s * i / n_pop
    return [-flow, flow - gamma * i, gamma * i]


def _seir_rhs(y, t, beta, sigma, gamma, n_pop):
    s, e, i, r = y
    infection = beta * s * i / n_pop
    return [-infection, infection - sigma * e, sigma * e - gamma * i,
            gamma * i]


def _integrate(rhs, y0, t, args):
    solution = odeint(rhs, y0, t, args=args)
    return np.clip(np.asarray(solution, dtype=float), 0.0, None)


def _multistart_fit(residual_fn, starts, lower, upper):
    """Run bounded least squares from each start and return the best result."""
    lower = np.asarray(lower, dtype=float)
    upper = np.asarray(upper, dtype=float)
    margin = 1e-6 * (upper - lower)
    best = None
    for start in starts:
        x0 = np.clip(np.asarray(start, dtype=float),
                     lower + margin, upper - margin)
        try:
            result = least_squares(residual_fn, x0, bounds=(lower, upper),
                                   method="trf", max_nfev=300)
        except Exception as exc:  # solver or ODE failures are non-fatal here
            logger.warning("fit from start %s failed: %s", start, exc)
            continue
        if not np.all(np.isfinite(result.fun)):
            continue
        if best is None or result.cost < best.cost:
            best = result
    if best is None:
        raise RuntimeError("parameter estimation did not converge from any "
                           "starting point")
    return best


def _standard_errors(result):
    """Approximate parameter standard errors from the Jacobian."""
    jac = np.asarray(result.jac, dtype=float)
    m, n = jac.shape
    dof = max(m - n, 1)
    variance = 2.0 * result.cost / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * variance
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n, np.nan)


def _metrics(observed, predicted):
    """MSE, RMSE, MAE and R^2 between observed and predicted series."""
    observed = np.asarray(observed, dtype=float)
    err = np.asarray(predicted, dtype=float) - observed
    mse = float(np.mean(err ** 2))
    ss_tot = float(np.sum((observed - observed.mean()) ** 2))
    ss_res = float(np.sum(err ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    return {"mse": mse, "rmse": math.sqrt(mse),
            "mae": float(np.mean(np.abs(err))), "r2": r2}


def _package(model_name, names, result, fitted, observed, derived=None):
    """Assemble the standard estimation result dictionary."""
    params = {name: float(v) for name, v in zip(names, result.x)}
    std = _standard_errors(result)
    std_map = {name: float(se) for name, se in zip(names, std)}
    all_params = dict(params)
    all_params.update(derived or {})
    metrics = {var: _metrics(observed[var], fitted[var]) for var in observed}
    return {
        "model": model_name,
        "params": all_params,
        "std_errors": std_map,
        "cost": float(result.cost),
        "success": bool(result.success),
        "fitted": fitted,
        "metrics": metrics,
    }


def _prepare(data, key):
    return np.asarray(data[key], dtype=float)


def fit_si(data, n_pop):
    """Fit the SI model (effective rate beta*r) to the active infected I(t)."""
    observed_i = _prepare(data, "I")
    t = np.arange(observed_i.size, dtype=float)
    i0 = max(float(observed_i[0]), 1e-6)
    s0 = n_pop - i0
    scale = max(float(observed_i.max()), 1.0)

    def simulate(p):
        return _integrate(_si_rhs, [s0, i0], t, (p[0], n_pop))

    def residual(p):
        return (simulate(p)[:, 1] - observed_i) / scale

    result = _multistart_fit(residual, [[0.05], [0.3], [1.0]],
                             [1e-6], [10.0])
    sol = simulate(result.x)
    fitted = {"S": sol[:, 0], "I": sol[:, 1]}
    return _package("SI", ["beta_eff"], result, fitted, {"I": observed_i})


def fit_sir(data, n_pop):
    """Fit beta and gamma of the SIR model to I(t) and R(t)."""
    observed_i = _prepare(data, "I")
    observed_r = _prepare(data, "R")
    t = np.arange(observed_i.size, dtype=float)
    i0 = max(float(observed_i[0]), 1e-6)
    r0 = max(float(observed_r[0]), 0.0)
    s0 = n_pop - i0 - r0
    scale_i = max(float(observed_i.max()), 1.0)
    scale_r = max(float(observed_r.max()), 1.0)

    def simulate(p):
        return _integrate(_sir_rhs, [s0, i0, r0], t, (p[0], p[1], n_pop))

    def residual(p):
        sol = simulate(p)
        return np.concatenate([(sol[:, 1] - observed_i) / scale_i,
                               (sol[:, 2] - observed_r) / scale_r])

    starts = [[0.2, 0.1], [0.5, 0.2], [1.0, 0.5]]
    result = _multistart_fit(residual, starts, [1e-6, 1e-6], [10.0, 5.0])
    sol = simulate(result.x)
    beta, gamma = float(result.x[0]), float(result.x[1])
    derived = {"R0_basic": beta / gamma if gamma > 0 else float("inf")}
    fitted = {"S": sol[:, 0], "I": sol[:, 1], "R": sol[:, 2]}
    return _package("SIR", ["beta", "gamma"], result, fitted,
                    {"I": observed_i, "R": observed_r}, derived)


def fit_seir(data, n_pop):
    """Fit beta, sigma and gamma of the SEIR model to I(t) and R(t)."""
    observed_e = _prepare(data, "E")
    observed_i = _prepare(data, "I")
    observed_r = _prepare(data, "R")
    t = np.arange(observed_i.size, dtype=float)
    e0 = max(float(observed_e[0]), 0.0)
    i0 = max(float(observed_i[0]), 1e-6)
    r0 = max(float(observed_r[0]), 0.0)
    s0 = n_pop - e0 - i0 - r0
    scale_i = max(float(observed_i.max()), 1.0)
    scale_r = max(float(observed_r.max()), 1.0)

    def simulate(p):
        return _integrate(_seir_rhs, [s0, e0, i0, r0], t,
                          (p[0], p[1], p[2], n_pop))

    def residual(p):
        sol = simulate(p)
        return np.concatenate([(sol[:, 2] - observed_i) / scale_i,
                               (sol[:, 3] - observed_r) / scale_r])

    starts = [[0.3, 0.2, 0.1], [0.6, 0.5, 0.2], [1.0, 0.2, 0.5]]
    result = _multistart_fit(residual, starts,
                             [1e-6, 1e-6, 1e-6], [10.0, 5.0, 5.0])
    sol = simulate(result.x)
    beta, sigma, gamma = (float(v) for v in result.x)
    derived = {"R0_beta_over_gamma": beta / gamma if gamma > 0 else float("inf")}
    fitted = {"S": sol[:, 0], "E": sol[:, 1], "I": sol[:, 2], "R": sol[:, 3]}
    return _package("SEIR", ["beta", "sigma", "gamma"], result, fitted,
                    {"I": observed_i, "R": observed_r}, derived)


def write_estimation_report(results, path, n_days, n_pop):
    """Write the parameter estimation results to a text file."""
    lines = [
        "Parameter estimation results",
        f"Population N = {n_pop}",
        f"Observation days = {n_days}",
        "",
    ]
    for res in results:
        lines.append(f"Model: {res['model']}")
        for name, value in res["params"].items():
            se = res["std_errors"].get(name, float("nan"))
            lines.append(f"  {name} = {value:.6g} (standard error {se:.6g})")
        for var, metric in res["metrics"].items():
            lines.append(
                f"  fit to {var}: RMSE={metric['rmse']:.4f}, "
                f"MAE={metric['mae']:.4f}, R2={metric['r2']:.4f}")
        lines.append(f"  residual cost = {res['cost']:.6g}, "
                     f"converged = {res['success']}")
        lines.append("")
    write_lines(path, lines)
    return path
