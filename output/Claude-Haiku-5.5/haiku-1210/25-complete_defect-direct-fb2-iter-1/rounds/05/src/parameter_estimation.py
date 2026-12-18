"""Parameter estimation for the SIR and SEIR models using observed data."""

import logging

import numpy as np
from scipy.optimize import least_squares, minimize

from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from validation import check_finite_array, check_positive

logger = logging.getLogger(__name__)

_LOWER = 1e-6
_UPPER = 5.0


def _standard_errors(residual_fn, x):
    """Approximate standard errors from the forward-difference Jacobian."""
    x = np.asarray(x, dtype=float)
    r0 = np.asarray(residual_fn(x), dtype=float)
    jac = np.empty((r0.size, x.size))
    for j in range(x.size):
        step = 1e-6 * max(abs(x[j]), 1e-3)
        x_step = x.copy()
        x_step[j] += step
        jac[:, j] = (np.asarray(residual_fn(x_step), dtype=float) - r0) / step
    dof = max(r0.size - x.size, 1)
    s2 = float(r0 @ r0) / dof
    cov = np.linalg.pinv(jac.T @ jac) * s2
    return np.sqrt(np.clip(np.diag(cov), 0.0, None))


def _fit_metrics(pairs):
    """RMSE, MAE and R^2 for each (prediction, observation) pair."""
    metrics = {}
    for name, (pred, obs) in pairs.items():
        pred = np.asarray(pred, dtype=float)
        obs = np.asarray(obs, dtype=float)
        err = pred - obs
        metrics[f"{name}_RMSE"] = float(np.sqrt(np.mean(err ** 2)))
        metrics[f"{name}_MAE"] = float(np.mean(np.abs(err)))
        sst = float(np.sum((obs - obs.mean()) ** 2))
        metrics[f"{name}_R2"] = (float(1.0 - np.sum(err ** 2) / sst)
                                 if sst > 0 else float("nan"))
    return metrics


class ParameterEstimator:
    """Fit SIR and SEIR parameters to daily S/E/I/R observations.

    Args:
        observed: Mapping with arrays "I" and "R" (required) and optionally
            "S" and "E", all with one value per day (day 0 first).
        population: Total population N.
        fit_dt: Integration step (days) used inside the fitting loop.
    """

    def __init__(self, observed, population, fit_dt=0.1):
        self.N = check_positive("population", population)
        self.fit_dt = check_positive("fit_dt", fit_dt)
        self.observed = {}
        for key in ("S", "E", "I", "R"):
            if observed.get(key) is not None:
                self.observed[key] = check_finite_array(key, observed[key])
        if "I" not in self.observed or "R" not in self.observed:
            raise ValueError("observed data must contain 'I' and 'R'")
        lengths = {len(values) for values in self.observed.values()}
        if len(lengths) != 1:
            raise ValueError("observed series must have equal lengths")
        self.n_days = lengths.pop() - 1
        if self.n_days < 3:
            raise ValueError("at least four observations are required")

    def _fit(self, residual_fn, starts, lower, upper):
        """Multi-start least squares followed by a Nelder-Mead polish."""
        lower = np.asarray(lower, dtype=float)
        upper = np.asarray(upper, dtype=float)
        best = None
        for start in starts:
            x0 = np.clip(np.asarray(start, dtype=float), lower, upper)
            try:
                result = least_squares(residual_fn, x0, bounds=(lower, upper),
                                       method="trf", max_nfev=500)
            except ValueError as exc:
                logger.warning("starting point %s failed: %s", start, exc)
                continue
            if best is None or result.cost < best.cost:
                best = result
        if best is None:
            raise RuntimeError("parameter estimation failed for all starting points")

        def sse(params):
            try:
                resid = residual_fn(params)
            except ValueError:
                return np.inf
            return float(np.dot(resid, resid))

        sse_best = sse(best.x)
        polished = minimize(sse, best.x, method="Nelder-Mead",
                            bounds=list(zip(lower, upper)),
                            options={"maxiter": 2000, "xatol": 1e-9,
                                     "fatol": 1e-12})
        if np.isfinite(polished.fun) and polished.fun < sse_best * (1 - 1e-9):
            return polished.x, "Nelder-Mead polish of multi-start trf least squares"
        return best.x, "multi-start trf least squares"

    def estimate_sir(self):
        """Estimate beta and gamma of the SIR model.

        Returns:
            dict: parameters, standard_errors, relative_errors_percent,
            R0 (beta/gamma), metrics, algorithm and n_days.
        """
        i_obs = self.observed["I"]
        r_obs = self.observed["R"]
        i0 = float(i_obs[0])
        r0 = float(r_obs[0])
        s0 = self.N - i0 - r0
        if s0 < 0:
            raise ValueError("initial infected plus recovered exceed population")
        scale = max(float(np.max(i_obs)), float(np.max(r_obs)), 1.0)

        def simulate(params):
            model = SIRModel({"N": self.N, "beta": float(params[0]),
                              "gamma": float(params[1]), "S0": s0, "I0": i0,
                              "R0": r0, "days": self.n_days, "dt": self.fit_dt})
            return model.run_simulation()

        def residuals(params):
            sim = simulate(params)
            return np.concatenate([(sim["I"][1:] - i_obs[1:]) / scale,
                                   (sim["R"][1:] - r_obs[1:]) / scale])

        starts = [(0.1, 0.05), (0.3, 0.1), (0.5, 0.2), (0.2, 0.3)]
        x, algorithm = self._fit(residuals, starts, [_LOWER, _LOWER],
                                 [_UPPER, _UPPER])
        errors = _standard_errors(residuals, x)
        sim = simulate(x)
        names = ("beta", "gamma")
        params = {name: float(x[k]) for k, name in enumerate(names)}
        ses = {name: float(errors[k]) for k, name in enumerate(names)}
        rel = {name: (100.0 * ses[name] / abs(params[name])
                      if params[name] != 0 else float("nan")) for name in names}
        return {
            "model": "SIR",
            "parameters": params,
            "standard_errors": ses,
            "relative_errors_percent": rel,
            "R0": params["beta"] / params["gamma"],
            "metrics": _fit_metrics({"I": (sim["I"], i_obs),
                                     "R": (sim["R"], r_obs)}),
            "algorithm": algorithm,
            "n_days": self.n_days,
        }

    def estimate_seir(self):
        """Estimate beta, sigma and gamma of the SEIR model.

        Returns None if no exposed series was observed.
        """
        if "E" not in self.observed:
            logger.warning("no exposed series available; SEIR fit skipped")
            return None
        e_obs = self.observed["E"]
        i_obs = self.observed["I"]
        r_obs = self.observed["R"]
        e0 = float(e_obs[0])
        i0 = float(i_obs[0])
        r0 = float(r_obs[0])
        s0 = self.N - e0 - i0 - r0
        if s0 < 0:
            raise ValueError("initial compartments exceed population")
        scale = max(float(np.max(e_obs)), float(np.max(i_obs)),
                    float(np.max(r_obs)), 1.0)

        def simulate(params):
            model = SEIRModel({"N": self.N, "beta": float(params[0]),
                               "sigma": float(params[1]),
                               "gamma": float(params[2]), "S0": s0,
                               "E0": e0, "I0": i0, "R0": r0,
                               "days": self.n_days, "dt": self.fit_dt})
            return model.run_simulation()

        def residuals(params):
            sim = simulate(params)
            return np.concatenate([(sim["E"][1:] - e_obs[1:]) / scale,
                                   (sim["I"][1:] - i_obs[1:]) / scale,
                                   (sim["R"][1:] - r_obs[1:]) / scale])

        starts = [(0.3, 0.2, 0.1), (0.5, 0.3, 0.2), (0.2, 0.1, 0.1)]
        x, algorithm = self._fit(residuals, starts, [_LOWER] * 3, [_UPPER] * 3)
        errors = _standard_errors(residuals, x)
        sim = simulate(x)
        names = ("beta", "sigma", "gamma")
        params = {name: float(x[k]) for k, name in enumerate(names)}
        ses = {name: float(errors[k]) for k, name in enumerate(names)}
        rel = {name: (100.0 * ses[name] / abs(params[name])
                      if params[name] != 0 else float("nan")) for name in names}
        return {
            "model": "SEIR",
            "parameters": params,
            "standard_errors": ses,
            "relative_errors_percent": rel,
            "R0": params["beta"] / params["gamma"],
            "metrics": _fit_metrics({"E": (sim["E"], e_obs),
                                     "I": (sim["I"], i_obs),
                                     "R": (sim["R"], r_obs)}),
            "algorithm": algorithm,
            "n_days": self.n_days,
        }
