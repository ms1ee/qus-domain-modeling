"""Parameter estimation for the SI, SIR and SEIR models.

Parameters are fitted to observed active infectious cases (I) and, when
available, recovered cases (R).  Two algorithms are run from the same start
point: trust-region reflective nonlinear least squares and Nelder-Mead simplex
search; the solution with the smaller sum of squared residuals is kept.
Standard errors come from the covariance estimate s^2 (J^T J)^-1, with J a
finite-difference Jacobian of the residuals at the solution.
"""

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares, minimize

from io_utils import write_lines

PARAM_BOUNDS = (1e-6, 5.0)


def _si_curve(beta, S0, I0, N, t):
    def rhs(y, _t):
        S, I = y
        new = beta * S * I / N
        return [-new, new]

    return odeint(rhs, [S0, I0], t)


def _sir_curve(beta, gamma, S0, I0, R0, N, t):
    def rhs(y, _t):
        S, I, _R = y
        new = beta * S * I / N
        return [-new, new - gamma * I, gamma * I]

    return odeint(rhs, [S0, I0, R0], t)


def _seir_curve(beta, sigma, gamma, S0, E0, I0, R0, N, t):
    def rhs(y, _t):
        S, E, I, _R = y
        new = beta * S * I / N
        return [-new, new - sigma * E, sigma * E - gamma * I, gamma * I]

    return odeint(rhs, [S0, E0, I0, R0], t)


def _numerical_jacobian(fun, x, eps=1e-6):
    """Forward-difference Jacobian of ``fun`` at ``x``."""
    f0 = fun(x)
    jac = np.empty((f0.size, x.size))
    for j in range(x.size):
        h = eps * max(1.0, abs(x[j]))
        x_step = x.copy()
        x_step[j] += h
        jac[:, j] = (fun(x_step) - f0) / h
    return jac


def _rmse(a, b):
    return float(np.sqrt(np.mean((np.asarray(a) - np.asarray(b)) ** 2)))


def _mae(a, b):
    return float(np.mean(np.abs(np.asarray(a) - np.asarray(b))))


class ParameterEstimator:
    """Fit SI, SIR and SEIR parameters to daily observations."""

    def __init__(self, N, I_obs, R_obs=None, E_obs=None):
        if N is None or N <= 0:
            raise ValueError("population N must be positive")
        self.N = float(N)
        self.I_obs = np.asarray(I_obs, dtype=float)
        if self.I_obs.size < 5:
            raise ValueError("at least 5 observations are required for parameter estimation")
        if not np.all(np.isfinite(self.I_obs)):
            raise ValueError("observed I contains non-finite values")
        n = self.I_obs.size
        self.R_obs = None if R_obs is None else np.asarray(R_obs, dtype=float)
        if self.R_obs is not None and self.R_obs.size != n:
            raise ValueError("R_obs length does not match I_obs")
        self.E_obs = None if E_obs is None else np.asarray(E_obs, dtype=float)
        self.t = np.arange(n, dtype=float)
        self.I0 = max(float(self.I_obs[0]), 1.0)
        self.R0 = max(float(self.R_obs[0]), 0.0) if self.R_obs is not None else 0.0
        self.E0 = max(float(self.E_obs[0]), 0.0) if self.E_obs is not None else 0.0
        self.S0 = self.N - self.I0 - self.R0 - self.E0
        if self.S0 <= 0:
            raise ValueError("initial conditions exceed the population size")
        scale_candidates = [float(np.max(np.abs(self.I_obs)))]
        if self.R_obs is not None:
            scale_candidates.append(float(np.max(np.abs(self.R_obs))))
        self.scale = max(1.0, max(scale_candidates))

    def _fit(self, model_fn, x0, names):
        """Fit parameters with two algorithms and keep the better one."""
        lower = np.full(len(x0), PARAM_BOUNDS[0])
        upper = np.full(len(x0), PARAM_BOUNDS[1])
        x0 = np.clip(np.asarray(x0, dtype=float), lower, upper)

        def residuals(x):
            pred_i, pred_r = model_fn(x)
            parts = [(pred_i - self.I_obs) / self.scale]
            if self.R_obs is not None and pred_r is not None:
                parts.append((pred_r - self.R_obs) / self.scale)
            return np.nan_to_num(np.concatenate(parts), nan=1e3, posinf=1e3, neginf=-1e3)

        def sse(x):
            return float(np.sum(residuals(x) ** 2))

        candidates = []
        ls = least_squares(residuals, x0, bounds=(lower, upper), method="trf")
        candidates.append(("least_squares (trf)", ls.x))
        nm = minimize(
            sse, x0, method="Nelder-Mead", bounds=list(zip(lower, upper)),
            options={"maxiter": 4000, "xatol": 1e-9, "fatol": 1e-10},
        )
        candidates.append(("Nelder-Mead simplex", nm.x))
        method, x_best = min(candidates, key=lambda c: sse(c[1]))

        res = residuals(x_best)
        jac = _numerical_jacobian(residuals, x_best)
        dof = res.size - x_best.size
        s2 = float(np.sum(res ** 2) / dof) if dof > 0 else float("nan")
        try:
            cov = np.linalg.pinv(jac.T @ jac) * s2
            std_errors = np.sqrt(np.abs(np.diag(cov)))
        except np.linalg.LinAlgError:
            std_errors = np.full(x_best.size, float("nan"))

        pred_i, pred_r = model_fn(x_best)
        result = {
            "method": method,
            "params": dict(zip(names, (float(v) for v in x_best))),
            "std_errors": dict(zip(names, (float(v) for v in std_errors))),
            "sse": sse(x_best),
            "rmse_I": _rmse(pred_i, self.I_obs),
            "mae_I": _mae(pred_i, self.I_obs),
            "rmse_R": None,
            "mae_R": None,
            "predicted_I": np.asarray(pred_i, dtype=float),
            "predicted_R": None if pred_r is None else np.asarray(pred_r, dtype=float),
            "R0": None,
        }
        if self.R_obs is not None and pred_r is not None:
            result["rmse_R"] = _rmse(pred_r, self.R_obs)
            result["mae_R"] = _mae(pred_r, self.R_obs)
        return result

    def fit_si(self):
        """Fit the SI transmission rate beta (fitted to I only)."""
        S0 = self.N - self.I0

        def model(x):
            sol = _si_curve(x[0], S0, self.I0, self.N, self.t)
            return sol[:, 1], None

        est = self._fit(model, [0.2], ["beta"])
        est["model"] = "SI"
        return est

    def fit_sir(self):
        """Fit transmission rate beta and recovery rate gamma of the SIR model."""
        if self.R_obs is None:
            raise ValueError("SIR fitting requires recovered data R_obs")

        def model(x):
            sol = _sir_curve(x[0], x[1], self.S0, self.I0, self.R0, self.N, self.t)
            return sol[:, 1], sol[:, 2]

        est = self._fit(model, [0.2, 0.1], ["beta", "gamma"])
        est["model"] = "SIR"
        est["R0"] = est["params"]["beta"] / est["params"]["gamma"]
        return est

    def fit_seir(self):
        """Fit beta, sigma and gamma of the SEIR model."""
        if self.R_obs is None:
            raise ValueError("SEIR fitting requires recovered data R_obs")

        def model(x):
            sol = _seir_curve(
                x[0], x[1], x[2], self.S0, self.E0, self.I0, self.R0, self.N, self.t
            )
            return sol[:, 2], sol[:, 3]

        est = self._fit(model, [0.2, 0.1, 0.1], ["beta", "sigma", "gamma"])
        est["model"] = "SEIR"
        est["R0"] = est["params"]["beta"] / est["params"]["gamma"]
        return est


def write_estimation_report(path, estimates):
    """Write fitted values, standard errors and error metrics to a text file.

    Parameters
    ----------
    estimates : dict
        Mapping of model name ("SI", "SIR", "SEIR") to the dict returned by the
        corresponding fit method.
    """
    lines = ["Parameter estimation results", "=" * 40, ""]
    for name, est in estimates.items():
        lines.append(f"Model: {name}")
        lines.append(f"  Algorithm: {est['method']}")
        for param, value in est["params"].items():
            se = est["std_errors"][param]
            lines.append(f"  {param} = {value:.6g} (standard error {se:.3g})")
        if est.get("R0") is not None:
            lines.append(f"  Basic reproduction number R0 = beta/gamma = {est['R0']:.4f}")
        lines.append(f"  Sum of squared normalised residuals = {est['sse']:.4g}")
        lines.append(f"  RMSE (I) = {est['rmse_I']:.4f}, MAE (I) = {est['mae_I']:.4f}")
        if est.get("rmse_R") is not None:
            lines.append(f"  RMSE (R) = {est['rmse_R']:.4f}, MAE (R) = {est['mae_R']:.4f}")
        lines.append("")
    return write_lines(path, lines)
