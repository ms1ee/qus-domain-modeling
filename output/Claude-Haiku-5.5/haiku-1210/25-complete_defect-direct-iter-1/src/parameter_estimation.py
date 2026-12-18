"""Parameter estimation for the SIR and SEIR models using observed data.

Fitting uses bounded nonlinear least squares (scipy.optimize.least_squares,
trust-region reflective method) with several starting points; the best fit
(lowest cost) is kept. Standard errors come from the Jacobian at the solution.
"""

import logging

import numpy as np
from scipy.optimize import least_squares

import config
import io_utils
from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)


class ParameterEstimator:
    """Fits SIR and SEIR parameters to daily observed compartments."""

    def __init__(self, population, dt=None):
        """population: total population N; dt: integration step in days."""
        if isinstance(population, bool) or not population > 0:
            raise ValueError("population must be a positive number")
        self.N = float(population)
        self.dt = config.FIT_DT if dt is None else dt

    @staticmethod
    def _scale(observed):
        """Normalisation scale of an observed series (at least 1)."""
        return max(float(np.max(np.abs(observed))), 1.0)

    @staticmethod
    def _check_series(*series):
        """Ensure all series are 1-D, equal length and at least 3 points long."""
        arrays = [np.asarray(s, dtype=float).ravel() for s in series]
        lengths = {a.size for a in arrays}
        if len(lengths) != 1:
            raise ValueError("observed series must have equal length")
        if arrays[0].size < 3:
            raise ValueError("at least three observations are required")
        if not all(np.all(np.isfinite(a)) for a in arrays):
            raise ValueError("observed series contain non-finite values")
        return arrays

    @staticmethod
    def _multistart_fit(residual, starts, lower, upper, names):
        """Run least squares from each start; return (parameter dict, best result)."""
        best = None
        for start in starts:
            try:
                result = least_squares(residual, start, bounds=(lower, upper),
                                       method="trf", max_nfev=400)
            except (ValueError, RuntimeError, FloatingPointError) as exc:
                logger.warning("estimation from start %s failed: %s", start, exc)
                continue
            if not np.all(np.isfinite(result.fun)):
                continue
            if best is None or result.cost < best.cost:
                best = result
        if best is None:
            raise RuntimeError("parameter estimation failed for all starting points")

        dof = max(best.fun.size - best.x.size, 1)
        sigma2 = 2.0 * best.cost / dof
        try:
            cov = sigma2 * np.linalg.pinv(best.jac.T @ best.jac)
            std_err = np.sqrt(np.clip(np.diag(cov), 0.0, None))
        except np.linalg.LinAlgError:
            std_err = np.full(best.x.size, np.nan)
        params = {name: {"value": float(v), "se": float(s)}
                  for name, v, s in zip(names, best.x, std_err)}
        return params, best

    def fit_sir(self, i_obs, r_obs):
        """Fit beta and gamma of the SIR model to infectious and recovered data.

        Initial conditions come from day 0 of the data: I0 = max(I[0], 1),
        R0 = R[0], S0 = N - I0 - R0. Returns a dict with keys: model,
        parameters ({name: {value, se}}), R0, rmse_I, rmse_R, cost, predicted
        (arrays S, I, R), config (the fitted configuration) and initial.
        """
        i_arr, r_arr = self._check_series(i_obs, r_obs)
        days = i_arr.size - 1
        i0 = max(float(i_arr[0]), 1.0)
        r0 = max(float(r_arr[0]), 0.0)
        s0 = self.N - i0 - r0
        if s0 < 0:
            raise ValueError("initial conditions exceed the population")
        scale_i, scale_r = self._scale(i_arr), self._scale(r_arr)

        def build(beta, gamma):
            return {"N": self.N, "beta": beta, "gamma": gamma, "S0": s0, "I0": i0,
                    "R0": r0, "days": days, "dt": self.dt}

        def residual(x):
            out = SIRModel(build(x[0], x[1])).run_simulation()
            return np.concatenate([(out["I"] - i_arr) / scale_i,
                                   (out["R"] - r_arr) / scale_r])

        starts = [[0.5, 0.1], [0.2, 0.05], [1.0, 0.2]]
        params, best = self._multistart_fit(residual, starts,
                                            [1e-6, 1e-6], [5.0, 5.0],
                                            ["beta", "gamma"])
        cfg = build(params["beta"]["value"], params["gamma"]["value"])
        pred = SIRModel(cfg).run_simulation()
        gamma_val = params["gamma"]["value"]
        return {
            "model": "SIR",
            "parameters": params,
            "R0": params["beta"]["value"] / gamma_val,
            "rmse_I": float(np.sqrt(np.mean((pred["I"] - i_arr) ** 2))),
            "rmse_R": float(np.sqrt(np.mean((pred["R"] - r_arr) ** 2))),
            "cost": float(best.cost),
            "predicted": pred,
            "config": cfg,
            "initial": {"S0": s0, "I0": i0, "R0": r0},
        }

    def fit_seir(self, e_obs, i_obs, r_obs):
        """Fit beta, sigma and gamma of the SEIR model.

        The exposed series provides the initial condition E0 = max(E[0], 0);
        the fit uses the infectious and recovered series. Returns the same
        structure as fit_sir.
        """
        e_arr, i_arr, r_arr = self._check_series(e_obs, i_obs, r_obs)
        days = i_arr.size - 1
        e0 = max(float(e_arr[0]), 0.0)
        i0 = max(float(i_arr[0]), 1.0)
        r0 = max(float(r_arr[0]), 0.0)
        s0 = self.N - e0 - i0 - r0
        if s0 < 0:
            raise ValueError("initial conditions exceed the population")
        scale_i, scale_r = self._scale(i_arr), self._scale(r_arr)

        def build(beta, sigma, gamma):
            return {"N": self.N, "beta": beta, "sigma": sigma, "gamma": gamma,
                    "S0": s0, "E0": e0, "I0": i0, "R0": r0,
                    "days": days, "dt": self.dt}

        def residual(x):
            out = SEIRModel(build(x[0], x[1], x[2])).run_simulation()
            return np.concatenate([(out["I"] - i_arr) / scale_i,
                                   (out["R"] - r_arr) / scale_r])

        starts = [[0.5, 0.2, 0.1], [0.2, 0.1, 0.05], [1.0, 0.3, 0.2]]
        params, best = self._multistart_fit(residual, starts,
                                            [1e-6, 1e-3, 1e-6], [5.0, 5.0, 5.0],
                                            ["beta", "sigma", "gamma"])
        cfg = build(params["beta"]["value"], params["sigma"]["value"],
                    params["gamma"]["value"])
        pred = SEIRModel(cfg).run_simulation()
        gamma_val = params["gamma"]["value"]
        return {
            "model": "SEIR",
            "parameters": params,
            "R0": params["beta"]["value"] / gamma_val,
            "rmse_I": float(np.sqrt(np.mean((pred["I"] - i_arr) ** 2))),
            "rmse_R": float(np.sqrt(np.mean((pred["R"] - r_arr) ** 2))),
            "cost": float(best.cost),
            "predicted": pred,
            "config": cfg,
            "initial": {"S0": s0, "E0": e0, "I0": i0, "R0": r0},
        }


def write_estimation_report(fits, path):
    """Write fitted parameters, standard errors and fit errors to a text file."""
    lines = ["Parameter estimation results (Hubei Province COVID-19 data)",
             "=" * 60]
    for fit in fits:
        lines.append(f"Model: {fit['model']}")
        for name, info in fit["parameters"].items():
            lines.append(f"  {name} = {info['value']:.6g} "
                         f"(standard error {info['se']:.6g})")
        lines.append(f"  R0 = beta/gamma = {fit['R0']:.6g}")
        lines.append(f"  RMSE infectious (I) = {fit['rmse_I']:.6g}")
        lines.append(f"  RMSE recovered (R)  = {fit['rmse_R']:.6g}")
        lines.append(f"  least-squares cost  = {fit['cost']:.6g}")
        lines.append("")
    return io_utils.write_text(path, "\n".join(lines) + "\n")
