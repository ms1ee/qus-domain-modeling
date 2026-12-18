"""Parameter estimation for the SI, SIR and SEIR models against observed data.

Estimation strategy: each model is fitted from several starting points with a
derivative-free Nelder-Mead search (bounded), followed by a bounded least-squares
refinement. Standard errors come from the Gauss-Newton covariance estimate
(J^T J)^-1 * s^2 evaluated with central finite differences.
"""
from __future__ import annotations

import logging
import os

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares, minimize

from validation import require_positive

logger = logging.getLogger(__name__)


# ----------------------------------------------------------------- ODE systems
def _si_rhs(y, t, beta, N):
    S, I = y
    infection = beta * S * I / N
    return [-infection, infection]


def _sir_rhs(y, t, beta, gamma, N):
    S, I, _ = y
    infection = beta * S * I / N
    return [-infection, infection - gamma * I, gamma * I]


def _seir_rhs(y, t, beta, sigma, gamma, N):
    S, E, I, _ = y
    infection = beta * S * I / N
    return [-infection, infection - sigma * E, sigma * E - gamma * I, gamma * I]


def simulate_si(params, N, I0, t):
    """Solve the SI model; columns are S and I. ``params = [beta]``."""
    sol = odeint(_si_rhs, [N - I0, I0], t, args=(float(params[0]), N))
    return sol


def simulate_sir(params, N, I0, R0, t):
    """Solve the SIR model; columns are S, I and R. ``params = [beta, gamma]``."""
    beta, gamma = float(params[0]), float(params[1])
    sol = odeint(_sir_rhs, [N - I0 - R0, I0, R0], t, args=(beta, gamma, N))
    return sol


def simulate_seir(params, N, E0, I0, R0, t):
    """Solve the SEIR model; columns are S, E, I and R. ``params = [beta, sigma, gamma]``.

    ``beta`` here is the effective transmission coefficient (beta * contact rate).
    """
    beta, sigma, gamma = float(params[0]), float(params[1]), float(params[2])
    sol = odeint(_seir_rhs, [N - E0 - I0 - R0, E0, I0, R0], t, args=(beta, sigma, gamma, N))
    return sol


# ------------------------------------------------------------------ helpers
def _as_series(t, *series):
    """Convert inputs to float arrays and check that they are consistent."""
    t_arr = np.asarray(t, dtype=float)
    arrays = [np.asarray(s, dtype=float) for s in series]
    if any(a.shape != t_arr.shape for a in arrays):
        raise ValueError("time and observation arrays must have the same length")
    if t_arr.size < 3:
        raise ValueError("at least 3 observations are required for parameter estimation")
    if any(not np.all(np.isfinite(a)) for a in arrays):
        raise ValueError("observations contain non-finite values")
    return (t_arr, *arrays)


def _scaled(pred, obs):
    """Residuals normalised by the largest observed magnitude (keeps series comparable)."""
    scale = max(float(np.max(np.abs(obs))), 1.0)
    residual = (np.asarray(pred, dtype=float) - obs) / scale
    return np.nan_to_num(residual, nan=1e6, posinf=1e6, neginf=-1e6)


def _numerical_jacobian(fn, x, rel_step=1e-6):
    """Central-difference Jacobian of the residual vector ``fn`` at ``x``."""
    f0 = fn(x)
    jac = np.empty((f0.size, x.size))
    for j in range(x.size):
        h = rel_step * max(abs(x[j]), 1e-3)
        x_plus = x.copy()
        x_minus = x.copy()
        x_plus[j] += h
        x_minus[j] -= h
        jac[:, j] = (fn(x_plus) - fn(x_minus)) / (2.0 * h)
    return jac


class ParameterEstimator:
    """Fits SI, SIR and SEIR models to observed daily series."""

    def __init__(self, population):
        self.N = require_positive("population", population)

    def _optimise(self, residual_fn, starts, lower, upper):
        """Multi-start bounded optimisation returning (best_x, sse)."""
        lower = np.asarray(lower, dtype=float)
        upper = np.asarray(upper, dtype=float)
        bounds = list(zip(lower, upper))

        def sse(p):
            return float(np.sum(residual_fn(p) ** 2))

        best_x, best_sse = None, np.inf
        for start in starts:
            x0 = np.clip(np.asarray(start, dtype=float), lower, upper)
            nm = minimize(
                sse, x0, method="Nelder-Mead", bounds=bounds,
                options={"maxiter": 1500, "xatol": 1e-9, "fatol": 1e-12},
            )
            candidate = np.clip(nm.x, lower, upper)
            candidates = [(candidate, sse(candidate))]
            try:
                ls = least_squares(
                    residual_fn, candidate, bounds=(lower, upper), method="trf", max_nfev=300
                )
                refined = np.clip(ls.x, lower, upper)
                candidates.append((refined, sse(refined)))
            except (ValueError, FloatingPointError) as exc:
                logger.warning("least-squares refinement failed: %s", exc)
            for x_c, s_c in candidates:
                if np.isfinite(s_c) and s_c < best_sse:
                    best_x, best_sse = x_c, s_c
        if best_x is None:
            raise RuntimeError("parameter estimation failed to produce a finite fit")
        return best_x, best_sse

    def _build_result(self, model, names, x, residual_fn, predictor):
        """Assemble the estimation result with standard errors."""
        residual = residual_fn(x)
        sse = float(np.sum(residual ** 2))
        m, p = residual.size, x.size
        jac = _numerical_jacobian(residual_fn, x)
        s2 = sse / max(m - p, 1)
        try:
            cov = np.linalg.pinv(jac.T @ jac) * s2
            std_err = np.sqrt(np.clip(np.diag(cov), 0.0, None))
        except np.linalg.LinAlgError:
            std_err = np.full(p, np.nan)
        return {
            "model": model,
            "params": {name: float(v) for name, v in zip(names, x)},
            "std_errors": {name: float(v) for name, v in zip(names, std_err)},
            "sse": sse,
            "rmse_scaled": float(np.sqrt(sse / m)),
            "n_obs": int(m),
            "predict": predictor,
        }

    def fit_si(self, t, I_obs):
        """Estimate beta of the SI model from the infectious series."""
        t, I_obs = _as_series(t, I_obs)
        N = self.N
        I0 = max(float(I_obs[0]), 1.0)

        def residuals(p):
            return _scaled(simulate_si(p, N, I0, t)[:, 1], I_obs)

        x, _ = self._optimise(residuals, [[0.2], [0.5], [1.0]], [1e-6], [10.0])

        def predictor(tt, params=x):
            sol = simulate_si(params, N, I0, np.asarray(tt, dtype=float))
            return {"S": sol[:, 0], "I": sol[:, 1]}

        return self._build_result("SI", ["beta"], x, residuals, predictor)

    def fit_sir(self, t, I_obs, R_obs):
        """Estimate beta and gamma of the SIR model from I and R series."""
        t, I_obs, R_obs = _as_series(t, I_obs, R_obs)
        N = self.N
        I0 = max(float(I_obs[0]), 1.0)
        R0 = max(float(R_obs[0]), 0.0)

        def residuals(p):
            sol = simulate_sir(p, N, I0, R0, t)
            return np.concatenate([_scaled(sol[:, 1], I_obs), _scaled(sol[:, 2], R_obs)])

        starts = [[0.3, 0.1], [0.1, 0.05], [0.6, 0.2]]
        x, _ = self._optimise(residuals, starts, [1e-6, 1e-6], [5.0, 2.0])

        def predictor(tt, params=x):
            sol = simulate_sir(params, N, I0, R0, np.asarray(tt, dtype=float))
            return {"S": sol[:, 0], "I": sol[:, 1], "R": sol[:, 2]}

        result = self._build_result("SIR", ["beta", "gamma"], x, residuals, predictor)
        result["derived"] = {"R0": float(x[0] / x[1])}
        return result

    def fit_seir(self, t, I_obs, R_obs, E_obs):
        """Estimate effective beta, sigma and gamma of the SEIR model."""
        t, I_obs, R_obs, E_obs = _as_series(t, I_obs, R_obs, E_obs)
        N = self.N
        I0 = max(float(I_obs[0]), 1.0)
        R0 = max(float(R_obs[0]), 0.0)
        E0 = max(float(E_obs[0]), 0.0)

        def residuals(p):
            sol = simulate_seir(p, N, E0, I0, R0, t)
            return np.concatenate([_scaled(sol[:, 2], I_obs), _scaled(sol[:, 3], R_obs)])

        starts = [[0.3, 0.2, 0.1], [0.2, 0.1, 0.1], [0.6, 0.3, 0.2]]
        x, _ = self._optimise(residuals, starts, [1e-6, 1e-6, 1e-6], [5.0, 2.0, 2.0])

        def predictor(tt, params=x):
            sol = simulate_seir(params, N, E0, I0, R0, np.asarray(tt, dtype=float))
            return {"S": sol[:, 0], "E": sol[:, 1], "I": sol[:, 2], "R": sol[:, 3]}

        result = self._build_result(
            "SEIR", ["beta", "sigma", "gamma"], x, residuals, predictor
        )
        result["derived"] = {"R0": float(x[0] / x[2])}
        return result


def write_estimation_report(results, path, population):
    """Write parameter estimates with standard errors to a text file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    lines = [
        "Parameter estimation results (Hubei Province COVID-19 data)",
        f"Population N = {population:.0f}",
        "Method: multi-start Nelder-Mead followed by bounded least-squares refinement.",
        "Residuals are normalised by the maximum observed value; SSE and RMSE are in those units.",
        "",
    ]
    for res in results:
        lines.append(f"[{res['model']}]")
        for name, value in res["params"].items():
            se = res["std_errors"][name]
            lines.append(f"{name} = {value:.6g} +/- {se:.3g}")
        for name, value in res.get("derived", {}).items():
            lines.append(f"{name} = {value:.6g}")
        lines.append(f"SSE = {res['sse']:.6g}")
        lines.append(f"RMSE (scaled) = {res['rmse_scaled']:.6g}")
        lines.append(f"Observations = {res['n_obs']}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    logger.info("parameter estimation report written to %s", path)
    return path
