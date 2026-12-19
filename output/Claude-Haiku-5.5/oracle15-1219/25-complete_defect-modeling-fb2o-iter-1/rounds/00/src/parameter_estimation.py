"""Parameter estimation for SI, SIR and SEIR models fitted to observed data.

Each model is simulated with the classes in ``models`` and fitted to the
observed compartments by bounded nonlinear least squares (several starting
points are tried). Standard errors come from the Jacobian at the optimum.
"""

import logging
import math
import os
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

LOGGER = logging.getLogger(__name__)
PENALTY = 1e3


@dataclass
class ParameterEstimate:
    """A fitted parameter with its standard error."""

    parameter_name: str
    value: float
    error: float


@dataclass
class FitResult:
    """Outcome of fitting one model to the observed data."""

    model_name: str
    estimates: list = field(default_factory=list)
    fitted: dict = field(default_factory=dict)
    rmse: dict = field(default_factory=dict)
    cost: float = float("nan")
    success: bool = False


def _standard_errors(result, n_params):
    """Return standard errors of the fitted parameters from the Jacobian."""
    jac = result.jac
    dof = max(result.fun.size - n_params, 1)
    s2 = 2.0 * result.cost / dof
    try:
        cov = np.linalg.pinv(jac.T @ jac) * s2
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        return np.full(n_params, float("nan"))


def _append_r0(fit):
    """Append the derived R0 = beta / gamma with propagated standard error."""
    est = {e.parameter_name: e for e in fit.estimates}
    beta, gamma = est["beta"], est["gamma"]
    if beta.value > 0 and gamma.value > 0:
        r0 = beta.value / gamma.value
        rel = math.sqrt((beta.error / beta.value) ** 2 + (gamma.error / gamma.value) ** 2)
        error = r0 * rel
    else:
        r0 = float("nan")
        error = float("nan")
    fit.estimates.append(ParameterEstimate("R0", float(r0), float(error)))


class ParameterEstimator:
    """Fit SI, SIR and SEIR models to daily S, E, I, R series."""

    def __init__(self, states, dt=0.25):
        required = ("S", "E", "I", "R")
        missing = [key for key in required if key not in states]
        if missing:
            raise ValueError(f"missing compartments: {missing}")
        self.data = {key: np.asarray(states[key], dtype=float) for key in required}
        lengths = {arr.size for arr in self.data.values()}
        if len(lengths) != 1:
            raise ValueError("compartment arrays must have equal length")
        self.n = lengths.pop()
        if self.n < 5:
            raise ValueError("at least 5 observations are required for fitting")
        for key, arr in self.data.items():
            if not np.all(np.isfinite(arr)):
                raise ValueError(f"non-finite values in compartment {key}")
        if not dt or dt <= 0:
            raise ValueError("dt must be positive")
        self.dt = float(dt)
        self.days = self.n - 1
        self.S0, self.E0, self.I0, self.R0 = (float(self.data[k][0]) for k in required)
        self.scale = max(float(np.max(self.data["I"])), float(np.max(self.data["R"])), 1.0)

    def _optimise(self, simulate, starts, lower, upper, observed):
        """Run bounded least squares from several starts and return the best result."""
        keys = list(observed)
        n_res = sum(observed[k].size for k in keys)

        def residuals(params):
            try:
                sim = simulate(params)
                parts = [(np.asarray(sim[k], dtype=float) - observed[k]) / self.scale
                         for k in keys]
                res = np.concatenate(parts)
                if not np.all(np.isfinite(res)):
                    raise FloatingPointError("non-finite residual")
                return res
            except (ValueError, FloatingPointError, ZeroDivisionError, OverflowError):
                return np.full(n_res, PENALTY)

        best = None
        for start in starts:
            try:
                result = least_squares(residuals, np.asarray(start, dtype=float),
                                       bounds=(lower, upper), method="trf", max_nfev=300)
            except (ValueError, RuntimeError) as exc:
                LOGGER.warning("optimisation start %s failed: %s", start, exc)
                continue
            if best is None or result.cost < best.cost:
                best = result
        if best is None:
            raise RuntimeError("all optimisation starts failed")
        return best

    def _build_result(self, model_name, names, result, simulate, observed):
        """Assemble a FitResult from an optimisation result."""
        errors = _standard_errors(result, len(names))
        estimates = [ParameterEstimate(name, float(value), float(err))
                     for name, value, err in zip(names, result.x, errors)]
        sim = simulate(result.x)
        fitted = {k: np.asarray(v, dtype=float) for k, v in sim.items() if k != "time"}
        rmse = {k: float(np.sqrt(np.mean((fitted[k] - observed[k]) ** 2))) for k in observed}
        return FitResult(model_name=model_name, estimates=estimates, fitted=fitted,
                         rmse=rmse, cost=float(result.cost), success=bool(result.success))

    def fit_si(self):
        """Fit the transmission coefficient beta*r of the SI model to active infected I."""
        total = self.S0 + self.I0
        observed = {"I": self.data["I"]}

        def simulate(params):
            return SIModel({"N": total, "beta": float(params[0]), "r": 1.0,
                            "S0": self.S0, "I0": self.I0, "days": self.days,
                            "dt": self.dt}).run_simulation()

        result = self._optimise(simulate, [(0.05,), (0.3,), (1.0,)],
                                [1e-6], [10.0], observed)
        return self._build_result("SI", ["beta_r"], result, simulate, observed)

    def fit_sir(self):
        """Fit beta and gamma of the SIR model to I and R; R0 is derived."""
        total = self.S0 + self.I0 + self.R0
        observed = {"I": self.data["I"], "R": self.data["R"]}

        def simulate(params):
            return SIRModel({"N": total, "beta": float(params[0]), "gamma": float(params[1]),
                             "S0": self.S0, "I0": self.I0, "R0": self.R0,
                             "days": self.days, "dt": self.dt}).run_simulation()

        starts = [(0.1, 0.05), (0.3, 0.1), (0.6, 0.2), (1.0, 0.3)]
        result = self._optimise(simulate, starts, [1e-6, 1e-6], [5.0, 5.0], observed)
        fit = self._build_result("SIR", ["beta", "gamma"], result, simulate, observed)
        _append_r0(fit)
        return fit

    def fit_seir(self):
        """Fit beta, sigma and gamma of the SEIR model to I and R; R0 is derived."""
        total = self.S0 + self.E0 + self.I0 + self.R0
        observed = {"I": self.data["I"], "R": self.data["R"]}

        def simulate(params):
            return SEIRModel({"N": total, "beta": float(params[0]),
                              "sigma": float(params[1]), "gamma": float(params[2]),
                              "S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0,
                              "days": self.days, "dt": self.dt}).run_simulation()

        starts = [(0.3, 0.2, 0.1), (0.5, 0.3, 0.2), (0.2, 0.1, 0.05)]
        result = self._optimise(simulate, starts, [1e-6, 1e-6, 1e-6],
                                [5.0, 5.0, 5.0], observed)
        fit = self._build_result("SEIR", ["beta", "sigma", "gamma"], result,
                                 simulate, observed)
        _append_r0(fit)
        return fit

    def fit_all(self):
        """Fit all three models.

        Returns:
            (list of FitResult, dict of model name -> error message for failures)
        """
        fits = []
        errors = {}
        for name, method in (("SI", self.fit_si), ("SIR", self.fit_sir),
                             ("SEIR", self.fit_seir)):
            try:
                fits.append(method())
            except (ValueError, RuntimeError) as exc:
                LOGGER.error("fitting %s failed: %s", name, exc)
                errors[name] = str(exc)
        return fits, errors


def write_estimates(path, fits, errors=None):
    """Write fitted parameters, standard errors and RMSE to a text file."""
    lines = ["Parameter estimation results", "=" * 40, ""]
    for fit in fits:
        lines.append(f"Model: {fit.model_name}")
        lines.append(f"  Converged: {fit.success}    cost = {fit.cost:.6e}")
        for est in fit.estimates:
            lines.append(f"  {est.parameter_name:<10s} value = {est.value:.6g}"
                         f"    error (SE) = {est.error:.6g}")
        for key, value in fit.rmse.items():
            lines.append(f"  RMSE({key}) = {value:.6g}")
        lines.append("")
    for name, message in (errors or {}).items():
        lines.append(f"{name}: fitting failed: {message}")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
