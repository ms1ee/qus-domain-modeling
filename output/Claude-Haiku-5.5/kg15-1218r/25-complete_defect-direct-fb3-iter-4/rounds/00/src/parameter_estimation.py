"""Parameter estimation for the SI, SIR and SEIR models fitted to observed Hubei data."""

import logging

import numpy as np
from scipy.optimize import least_squares

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.utils import require_positive, steps_per_day

LOGGER = logging.getLogger(__name__)


class ParameterEstimator:
    """Least-squares fitting of compartmental models to observed counts.

    SI is fitted to cumulative infections (I + R observed).
    SIR and SEIR are fitted to active infections I and recovered R (SEIR's
    exposed compartment is not observed, so it is left free).
    """

    MODEL_SPECS = {
        "SI": {
            "names": ("beta",),
            "starts": [(0.1,), (0.3,), (0.6,)],
            "lower": (1e-6,),
            "upper": (5.0,),
        },
        "SIR": {
            "names": ("beta", "gamma"),
            "starts": [(0.1, 0.05), (0.3, 0.1), (0.6, 0.2)],
            "lower": (1e-6, 1e-6),
            "upper": (5.0, 5.0),
        },
        "SEIR": {
            "names": ("beta", "sigma", "gamma"),
            "starts": [(0.3, 0.2, 0.1), (0.6, 0.3, 0.2), (1.0, 0.5, 0.3)],
            "lower": (1e-6, 1e-6, 1e-6),
            "upper": (5.0, 5.0, 5.0),
        },
    }
    METHODS = ("trf", "dogbox")

    def __init__(self, population, observed_I, observed_R, dt=0.5):
        self.N = require_positive("population", population)
        obs_i = np.asarray(observed_I, dtype=float).ravel()
        obs_r = np.asarray(observed_R, dtype=float).ravel()
        if obs_i.size != obs_r.size:
            raise ValueError("observed_I and observed_R must have equal length")
        if obs_i.size < 4:
            raise ValueError("at least 4 observations are required for estimation")
        if not (np.all(np.isfinite(obs_i)) and np.all(np.isfinite(obs_r))):
            raise ValueError("observations must be finite")
        if np.any(obs_i < 0) or np.any(obs_r < 0):
            raise ValueError("observations must be non-negative")
        steps_per_day(dt)
        self.obs_I = obs_i
        self.obs_R = obs_r
        self.obs_C = obs_i + obs_r
        self.days = obs_i.size - 1
        self.dt = float(dt)

    def predict(self, model_name, params):
        """Simulate a model with the given parameters.

        Returns:
            dict with "C" (cumulative infections), "I" and "R" (None for SI).
        """
        p = np.asarray(params, dtype=float)
        if model_name == "SI":
            model = SIModel({"N": self.N, "beta": float(p[0]), "r": 1.0,
                             "I0": float(self.obs_C[0]), "days": self.days, "dt": self.dt})
            out = model.run_simulation()
            return {"C": out["I"], "I": None, "R": None}
        if model_name == "SIR":
            model = SIRModel({"N": self.N, "beta": float(p[0]), "gamma": float(p[1]),
                              "I0": float(self.obs_I[0]), "R0": float(self.obs_R[0]),
                              "days": self.days, "dt": self.dt})
            out = model.run_simulation()
            return {"C": out["I"] + out["R"], "I": out["I"], "R": out["R"]}
        if model_name == "SEIR":
            model = SEIRModel({"N": self.N, "beta": float(p[0]), "sigma": float(p[1]),
                               "gamma": float(p[2]), "E0": 0.0,
                               "I0": float(self.obs_I[0]), "R0": float(self.obs_R[0]),
                               "days": self.days, "dt": self.dt})
            out = model.run_simulation()
            return {"C": out["I"] + out["R"], "I": out["I"], "R": out["R"]}
        raise ValueError(f"unknown model: {model_name}")

    def _residuals(self, params, model_name):
        """Scaled residual vector (fractions of the population)."""
        try:
            pred = self.predict(model_name, params)
        except ValueError:
            size = self.days + 1 if model_name == "SI" else 2 * (self.days + 1)
            return np.ones(size)
        if model_name == "SI":
            return (pred["C"] - self.obs_C) / self.N
        return np.concatenate([(pred["I"] - self.obs_I) / self.N,
                               (pred["R"] - self.obs_R) / self.N])

    def fit(self, model_name):
        """Estimate parameters of one model using multi-start least squares.

        Returns:
            dict with keys: model, parameters, std_errors, R0, cost, success,
            message, method, predicted (dict from predict()), rmse_cumulative.
        """
        if model_name not in self.MODEL_SPECS:
            raise ValueError(f"unknown model: {model_name}")
        spec = self.MODEL_SPECS[model_name]
        lower = np.asarray(spec["lower"], dtype=float)
        upper = np.asarray(spec["upper"], dtype=float)
        best = None
        best_method = None
        for method in self.METHODS:
            for start in spec["starts"]:
                try:
                    res = least_squares(
                        self._residuals, np.asarray(start, dtype=float),
                        args=(model_name,), bounds=(lower, upper), method=method,
                        max_nfev=300, ftol=1e-10, xtol=1e-10, gtol=1e-10)
                except (ValueError, RuntimeError, np.linalg.LinAlgError) as exc:
                    LOGGER.warning("%s fit (%s, start %s) failed: %s",
                                   model_name, method, start, exc)
                    continue
                if not np.isfinite(res.cost):
                    continue
                if best is None or res.cost < best.cost:
                    best = res
                    best_method = method
        if best is None:
            raise RuntimeError(f"parameter estimation failed for {model_name}")

        params = np.asarray(best.x, dtype=float)
        dof = max(best.fun.size - params.size, 1)
        s2 = float(np.sum(best.fun ** 2)) / dof
        try:
            cov = np.linalg.pinv(best.jac.T @ best.jac) * s2
            std_errors = np.sqrt(np.clip(np.diag(cov), 0.0, None))
        except np.linalg.LinAlgError:
            std_errors = np.full(params.size, np.nan)

        predicted = self.predict(model_name, params)
        names = spec["names"]
        if model_name == "SI":
            r0 = None
        else:
            r0 = float(params[0] / params[-1])
        rmse = float(np.sqrt(np.mean((predicted["C"] - self.obs_C) ** 2)))
        return {
            "model": model_name,
            "parameters": {n: float(v) for n, v in zip(names, params)},
            "std_errors": {n: float(v) for n, v in zip(names, std_errors)},
            "R0": r0,
            "cost": float(best.cost),
            "success": bool(best.success),
            "message": str(best.message),
            "method": best_method,
            "predicted": predicted,
            "rmse_cumulative": rmse,
        }
