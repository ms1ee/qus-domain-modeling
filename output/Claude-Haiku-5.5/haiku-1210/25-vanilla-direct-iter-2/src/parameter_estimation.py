"""Parameter estimation for SI, SIR and SEIR models fitted to observed data.

Fitting uses bounded nonlinear least squares (scipy.optimize.least_squares,
several starting points) followed by a Nelder-Mead refinement and a final
least-squares polish. Parameter standard errors come from the Jacobian at the
optimum.
"""

import logging
import os

import numpy as np
from scipy.optimize import least_squares, minimize

from models.numerics import rk4_integrate

logger = logging.getLogger(__name__)

FIT_DT = 0.1  # internal integration step for stiff-safe fitting

MODEL_SPECS = {
    "SI": {
        "states": ("S", "I"),
        "obs": ("I",),
        "names": ("beta_eff",),
        "bounds": ([1e-6], [5.0]),
        "starts": ([0.05], [0.3], [1.0]),
    },
    "SIR": {
        "states": ("S", "I", "R"),
        "obs": ("I", "R"),
        "names": ("beta", "gamma"),
        "bounds": ([1e-6, 1e-4], [5.0, 2.0]),
        "starts": ([0.1, 0.05], [0.3, 0.1], [0.6, 0.2]),
    },
    "SEIR": {
        "states": ("S", "E", "I", "R"),
        "obs": ("I", "R"),
        "names": ("beta_eff", "sigma", "gamma"),
        "bounds": ([1e-6, 1e-3, 1e-4], [5.0, 2.0, 2.0]),
        "starts": ([0.3, 0.2, 0.1], [0.6, 0.1, 0.2], [1.0, 0.5, 0.3]),
    },
}


def _spec(name):
    if name not in MODEL_SPECS:
        raise ValueError(f"unknown model '{name}'; expected one of {tuple(MODEL_SPECS)}")
    return MODEL_SPECS[name]


class ParameterEstimator:
    """Fit a compartmental model to observed daily S, E, I, R series.

    Parameters
    ----------
    N : float
        Total population.
    observed : dict
        Keys "S", "E", "I", "R" -> equal-length daily arrays (day 0 first).
    fit_days : int or None
        Number of days (from day 0) used for fitting; None uses all data.
    """

    def __init__(self, N, observed, fit_days=None):
        if N is None or float(N) <= 0:
            raise ValueError(f"abnormal population value: N must be positive, got {N}")
        self.N = float(N)
        self.observed = {key: np.asarray(observed[key], dtype=float) for key in ("S", "E", "I", "R")}
        lengths = {len(arr) for arr in self.observed.values()}
        if len(lengths) != 1:
            raise ValueError("observed series must all have the same length")
        self.n_obs = lengths.pop()
        if fit_days is None:
            fit_days = self.n_obs - 1
        if not 2 <= int(fit_days) <= self.n_obs - 1:
            raise ValueError(f"fit_days must lie in [2, {self.n_obs - 1}], got {fit_days}")
        self.fit_days = int(fit_days)

    # ------------------------------------------------------------ dynamics
    def initial_state(self, name):
        """Initial state vector taken from the first observed day."""
        return np.array([self.observed[s][0] for s in _spec(name)["states"]], dtype=float)

    def _derivative(self, name, p):
        N = self.N
        if name == "SI":
            beta = p[0]

            def f(t, y):
                new = beta * y[0] * y[1] / N
                return np.array([-new, new])
        elif name == "SIR":
            beta, gamma = p

            def f(t, y):
                new = beta * y[0] * y[1] / N
                return np.array([-new, new - gamma * y[1], gamma * y[1]])
        else:
            beta, sigma, gamma = p

            def f(t, y):
                new = beta * y[0] * y[2] / N
                return np.array([-new, new - sigma * y[1], sigma * y[1] - gamma * y[2], gamma * y[2]])
        return f

    def simulate(self, name, p, days=None):
        """Integrate the model with parameters ``p``.

        Returns
        -------
        dict
            State name -> daily array (days + 1 values).
        """
        days = self.n_obs - 1 if days is None else int(days)
        p = np.asarray(p, dtype=float)
        traj = rk4_integrate(self._derivative(name, p), self.initial_state(name), days, FIT_DT)
        return {state: traj[:, i] for i, state in enumerate(_spec(name)["states"])}

    # --------------------------------------------------------------- fitting
    def _residuals(self, p, name):
        sim = self.simulate(name, p, self.fit_days)
        parts = []
        for var in _spec(name)["obs"]:
            predicted = sim[var][1:]
            actual = self.observed[var][1:self.fit_days + 1]
            scale = max(float(np.max(np.abs(self.observed[var][:self.fit_days + 1]))), 1.0)
            parts.append((predicted - actual) / scale)
        residuals = np.concatenate(parts)
        return np.where(np.isfinite(residuals), residuals, 1e3)

    def _absolute_errors(self, name, p):
        sim = self.simulate(name, p, self.fit_days)
        rmse, mae = {}, {}
        for var in _spec(name)["obs"]:
            diff = sim[var][1:] - self.observed[var][1:self.fit_days + 1]
            rmse[var] = float(np.sqrt(np.mean(diff ** 2)))
            mae[var] = float(np.mean(np.abs(diff)))
        return rmse, mae

    def fit(self, name):
        """Estimate the parameters of model ``name`` ("SI", "SIR" or "SEIR").

        Returns
        -------
        dict
            Keys: model, names, params, std_errors, relative_error_pct, R0,
            rmse, mae, cost, success, fit_days, x.
        """
        spec = _spec(name)
        lb = np.asarray(spec["bounds"][0], dtype=float)
        ub = np.asarray(spec["bounds"][1], dtype=float)

        candidates = []
        for start in spec["starts"]:
            try:
                candidates.append(least_squares(
                    self._residuals, np.asarray(start, dtype=float), args=(name,),
                    bounds=(lb, ub), xtol=1e-10, ftol=1e-10, gtol=1e-10, max_nfev=500))
            except (ValueError, np.linalg.LinAlgError) as exc:
                logger.warning("least-squares start %s failed for %s: %s", start, name, exc)
        if not candidates:
            raise RuntimeError(f"parameter estimation failed for model {name}")
        best = min(candidates, key=lambda res: res.cost)

        nm = minimize(
            lambda p: float(np.sum(self._residuals(p, name) ** 2)),
            best.x, method="Nelder-Mead", bounds=list(zip(lb, ub)),
            options={"maxiter": 2000, "xatol": 1e-9, "fatol": 1e-14},
        )
        refined = least_squares(
            self._residuals, np.clip(nm.x, lb, ub), args=(name,), bounds=(lb, ub),
            xtol=1e-10, ftol=1e-10, gtol=1e-10, max_nfev=500)
        if refined.cost < best.cost:
            best = refined

        params = np.asarray(best.x, dtype=float)
        m, k = best.jac.shape
        dof = max(m - k, 1)
        s2 = 2.0 * best.cost / dof
        try:
            cov = np.linalg.pinv(best.jac.T @ best.jac) * s2
            std_errors = np.sqrt(np.clip(np.diag(cov), 0.0, None))
        except np.linalg.LinAlgError:
            std_errors = np.full(k, np.nan)

        names = spec["names"]
        relative = [100.0 * se / abs(p) if p != 0 else float("nan")
                    for se, p in zip(std_errors, params)]
        r0 = None
        if name == "SIR":
            r0 = float(params[0] / params[1])
        elif name == "SEIR":
            r0 = float(params[0] / params[2])
        rmse, mae = self._absolute_errors(name, params)

        result = {
            "model": name,
            "names": list(names),
            "params": {n: float(v) for n, v in zip(names, params)},
            "std_errors": {n: float(v) for n, v in zip(names, std_errors)},
            "relative_error_pct": {n: float(v) for n, v in zip(names, relative)},
            "R0": r0,
            "rmse": rmse,
            "mae": mae,
            "cost": float(2.0 * best.cost),
            "success": bool(best.success),
            "fit_days": self.fit_days,
            "x": params,
        }
        logger.info("fitted %s: %s", name, result["params"])
        return result


def estimate_all(N, observed, fit_days=None):
    """Fit SI, SIR and SEIR models; returns a dict of fit results."""
    results = {}
    for name in ("SI", "SIR", "SEIR"):
        estimator = ParameterEstimator(N, observed, fit_days=fit_days)
        results[name] = estimator.fit(name)
    return results


def save_estimation_report(results, path):
    """Write the fitted parameters, standard errors and error metrics to ``path``."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    lines = ["Parameter estimation results", "=" * 60, ""]
    for name, res in results.items():
        lines.append(f"Model: {name}")
        lines.append(f"  Fit window: days 0-{res['fit_days']}")
        for pname in res["names"]:
            value = res["params"][pname]
            se = res["std_errors"][pname]
            rel = res["relative_error_pct"][pname]
            lines.append(f"  {pname} = {value:.6f} +/- {se:.6f} (std. error, {rel:.2f}% relative)")
        if res["R0"] is not None:
            lines.append(f"  R0 = {res['R0']:.4f}")
        for var in res["rmse"]:
            lines.append(f"  {var}: RMSE = {res['rmse'][var]:.2f}, MAE = {res['mae'][var]:.2f}")
        lines.append(f"  Sum of squared normalized residuals = {res['cost']:.6g}")
        lines.append(f"  Optimizer converged = {res['success']}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    logger.info("parameter estimation report written to %s", path)
    return path
