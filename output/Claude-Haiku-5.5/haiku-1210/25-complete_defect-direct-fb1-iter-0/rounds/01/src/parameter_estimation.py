"""Parameter estimation for SI, SIR and SEIR models fitted to processed real data."""

import logging

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)

PENALTY = 1e6
LOWER_BOUND = 1e-6
SI_STARTS = ([0.05], [0.2], [0.5])
SIR_STARTS = ([0.2, 0.1], [0.5, 0.2], [1.0, 0.5])
SEIR_STARTS = ([0.5, 0.2, 0.1], [1.0, 0.3, 0.2], [0.3, 0.1, 0.05])


def _integrate(rhs, y0, t):
    """Integrate an ODE system and evaluate it at the time points t."""
    sol = solve_ivp(
        rhs,
        (float(t[0]), float(t[-1])),
        y0,
        t_eval=t,
        method="LSODA",
        rtol=1e-6,
        atol=1e-8,
    )
    if not sol.success or sol.y.shape[1] != len(t):
        raise RuntimeError(f"ODE integration failed: {sol.message}")
    return sol.y


def simulate_si(k, N, S0, I0, t):
    """Simulate the SI model with rate k = beta*r."""
    def rhs(_, y):
        rate = k * y[0] * y[1] / N
        return [-rate, rate]

    sim = _integrate(rhs, [S0, I0], t)
    return {"S": sim[0], "I": sim[1]}


def simulate_sir(beta, gamma, N, S0, I0, R0, t):
    """Simulate the SIR model."""
    def rhs(_, y):
        S, I, _R = y
        infection = beta * S * I / N
        return [-infection, infection - gamma * I, gamma * I]

    sim = _integrate(rhs, [S0, I0, R0], t)
    return {"S": sim[0], "I": sim[1], "R": sim[2]}


def simulate_seir(beta, sigma, gamma, N, S0, E0, I0, R0, t):
    """Simulate the SEIR model."""
    def rhs(_, y):
        S, E, I, _R = y
        infection = beta * S * I / N
        return [
            -infection,
            infection - sigma * E,
            sigma * E - gamma * I,
            gamma * I,
        ]

    sim = _integrate(rhs, [S0, E0, I0, R0], t)
    return {"S": sim[0], "E": sim[1], "I": sim[2], "R": sim[3]}


def _guard(residual, n_res):
    """Wrap a residual function so that failed evaluations return a penalty."""
    def wrapped(params):
        try:
            values = np.asarray(residual(params), dtype=float)
        except (RuntimeError, ValueError, FloatingPointError, OverflowError):
            return np.full(n_res, PENALTY)
        if values.shape != (n_res,) or not np.all(np.isfinite(values)):
            return np.full(n_res, PENALTY)
        return values
    return wrapped


def _fit(residual, starts, lower, upper, n_res):
    """Multi-start bounded least-squares fit; returns the best scipy result."""
    guarded = _guard(residual, n_res)
    lower = np.asarray(lower, dtype=float)
    upper = np.asarray(upper, dtype=float)
    best = None
    for start in starts:
        x0 = np.clip(np.asarray(start, dtype=float), lower + 1e-9, upper - 1e-9)
        try:
            result = least_squares(
                guarded,
                x0,
                bounds=(lower, upper),
                method="trf",
                max_nfev=300,
                xtol=1e-10,
                ftol=1e-10,
            )
        except (ValueError, RuntimeError) as exc:
            logger.warning("Least-squares start %s failed: %s", start, exc)
            continue
        if best is None or result.cost < best.cost:
            best = result
    if best is None or not np.isfinite(best.cost) or np.all(best.fun >= PENALTY):
        raise RuntimeError("parameter estimation failed to converge")
    return best


def _standard_errors(result):
    """Asymptotic standard errors from the Jacobian at the optimum."""
    n = result.fun.size
    p = result.x.size
    dof = max(n - p, 1)
    s2 = 2.0 * result.cost / dof
    try:
        cov = np.linalg.pinv(result.jac.T @ result.jac) * s2
        se = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except (np.linalg.LinAlgError, ValueError):
        se = np.full(p, np.nan)
    return [float(v) for v in se]


def _build_result(model, names, result, trajectory, observed):
    """Assemble the parameter, error and trajectory summary for one model fit."""
    params = {name: float(value) for name, value in zip(names, result.x)}
    errors = dict(zip(names, _standard_errors(result)))
    rmse, mae = {}, {}
    for key, obs in observed.items():
        diff = np.asarray(trajectory[key], dtype=float) - obs
        rmse[key] = float(np.sqrt(np.mean(diff ** 2)))
        mae[key] = float(np.mean(np.abs(diff)))
    r0 = None
    if "beta" in params and "gamma" in params and params["gamma"] > 0:
        r0 = params["beta"] / params["gamma"]
    return {
        "model": model,
        "parameters": params,
        "standard_errors": errors,
        "rmse": rmse,
        "mae": mae,
        "R0": r0,
        "cost": float(result.cost),
        "success": bool(result.success),
        "trajectory": trajectory,
        "observed": observed,
    }


def _time_axis(n):
    """Integer day axis of length n."""
    return np.arange(n, dtype=float)


def fit_si(I, N):
    """Fit the SI rate k = beta*r to active infectious counts I."""
    obs_I = np.asarray(I, dtype=float)
    t = _time_axis(len(obs_I))
    I0 = max(float(obs_I[0]), 1.0)
    S0 = N - I0
    scale = max(float(obs_I.max()), 1.0)

    def residual(p):
        sim = simulate_si(p[0], N, S0, I0, t)
        return (sim["I"] - obs_I) / scale

    result = _fit(residual, SI_STARTS, [LOWER_BOUND], [50.0], len(obs_I))
    traj = simulate_si(result.x[0], N, S0, I0, t)
    return _build_result("SI", ["k"], result, traj, {"I": obs_I})


def fit_sir(I, R, N):
    """Fit beta and gamma of the SIR model to active infectious I and removed R."""
    obs_I = np.asarray(I, dtype=float)
    obs_R = np.asarray(R, dtype=float)
    if obs_I.shape != obs_R.shape:
        raise ValueError("I and R series must have the same length")
    t = _time_axis(len(obs_I))
    I0 = max(float(obs_I[0]), 1.0)
    R0 = max(float(obs_R[0]), 0.0)
    S0 = N - I0 - R0
    if S0 <= 0:
        raise ValueError("initial susceptible count must be positive")
    scale_I = max(float(obs_I.max()), 1.0)
    scale_R = max(float(obs_R.max()), 1.0)

    def residual(p):
        sim = simulate_sir(p[0], p[1], N, S0, I0, R0, t)
        return np.concatenate([(sim["I"] - obs_I) / scale_I, (sim["R"] - obs_R) / scale_R])

    result = _fit(residual, SIR_STARTS, [LOWER_BOUND] * 2, [5.0] * 2, 2 * len(obs_I))
    traj = simulate_sir(result.x[0], result.x[1], N, S0, I0, R0, t)
    return _build_result("SIR", ["beta", "gamma"], result, traj,
                         {"I": obs_I, "R": obs_R})


def fit_seir(E, I, R, N):
    """Fit beta, sigma and gamma of the SEIR model to E, I and R series."""
    obs_E = np.asarray(E, dtype=float)
    obs_I = np.asarray(I, dtype=float)
    obs_R = np.asarray(R, dtype=float)
    if not (obs_E.shape == obs_I.shape == obs_R.shape):
        raise ValueError("E, I and R series must have the same length")
    t = _time_axis(len(obs_I))
    E0 = max(float(obs_E[0]), 0.0)
    I0 = max(float(obs_I[0]), 1.0)
    R0 = max(float(obs_R[0]), 0.0)
    S0 = N - E0 - I0 - R0
    if S0 <= 0:
        raise ValueError("initial susceptible count must be positive")
    scale_E = max(float(obs_E.max()), 1.0)
    scale_I = max(float(obs_I.max()), 1.0)
    scale_R = max(float(obs_R.max()), 1.0)

    def residual(p):
        sim = simulate_seir(p[0], p[1], p[2], N, S0, E0, I0, R0, t)
        return np.concatenate([
            (sim["E"] - obs_E) / scale_E,
            (sim["I"] - obs_I) / scale_I,
            (sim["R"] - obs_R) / scale_R,
        ])

    result = _fit(residual, SEIR_STARTS, [LOWER_BOUND] * 3, [5.0] * 3, 3 * len(obs_I))
    traj = simulate_seir(result.x[0], result.x[1], result.x[2], N, S0, E0, I0, R0, t)
    return _build_result("SEIR", ["beta", "sigma", "gamma"], result, traj,
                         {"E": obs_E, "I": obs_I, "R": obs_R})


def estimate_all(daily, population):
    """Fit SI, SIR and SEIR to the daily series; failed fits are omitted."""
    E = daily["E"]
    I = daily["I"]
    R = daily["R"]
    results = {}
    attempts = (
        ("SI", lambda: fit_si(I, population)),
        ("SIR", lambda: fit_sir(I, R, population)),
        ("SEIR", lambda: fit_seir(E, I, R, population)),
    )
    for name, func in attempts:
        try:
            results[name] = func()
            logger.info("Fitted %s model", name)
        except (RuntimeError, ValueError) as exc:
            logger.error("Parameter estimation for %s failed: %s", name, exc)
    return results


def write_parameter_estimation(results, path):
    """Write fitted parameter values, standard errors and error metrics to a text file."""
    from pathlib import Path

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Parameter estimation results (Hubei COVID-19 processed data)", "=" * 64]
    if not results:
        lines.append("No model could be fitted.")
    for name, res in results.items():
        lines.append("")
        lines.append(f"Model: {name}  (converged: {res['success']})")
        for key, value in res["parameters"].items():
            se = res["standard_errors"].get(key, float("nan"))
            lines.append(f"  {key:<8s} = {value:.6f}   std.error = {se:.6f}")
        if res["R0"] is not None:
            lines.append(f"  R0 (beta/gamma) = {res['R0']:.4f}")
        for key in res["rmse"]:
            lines.append(
                f"  {key} fit: RMSE = {res['rmse'][key]:.4f}, MAE = {res['mae'][key]:.4f}"
            )
        lines.append(f"  least-squares cost = {res['cost']:.6g}")
    text = "\n".join(lines) + "\n"
    path.write_text(text, encoding="utf-8")
    return text
