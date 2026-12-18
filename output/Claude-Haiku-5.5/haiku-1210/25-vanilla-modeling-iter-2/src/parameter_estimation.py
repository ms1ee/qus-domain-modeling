"""Least-squares parameter estimation for SI, SIR and SEIR models fitted to epidemic data."""

import math

import numpy as np
from scipy.optimize import least_squares

from config import HUBEI_POPULATION
from io_utils import write_lines
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel


class EstimationResult:
    """Fitted value and standard error of one model parameter."""

    def __init__(self, parameterName, fittedValue, estimationError):
        self.parameterName = parameterName
        self.fittedValue = float(fittedValue)
        self.estimationError = float(estimationError)

    def __repr__(self):
        return (f"EstimationResult({self.parameterName!r}, {self.fittedValue:.6g}, "
                f"{self.estimationError:.6g})")


class ParameterEstimator:
    """Fits SI, SIR and SEIR models to the daily compartment data.

    Fits use scipy.optimize.least_squares with box bounds; standard errors come from the
    Jacobian at the solution. Predictions are cumulative confirmed cases (I+R, or N-S for SI).
    """

    def __init__(self, method="least_squares", tolerance=1e-8, population=HUBEI_POPULATION):
        if method != "least_squares":
            raise ValueError(f"unsupported estimation method '{method}'")
        if not tolerance > 0:
            raise ValueError("tolerance must be positive")
        self.method = method
        self.tolerance = float(tolerance)
        self.population = int(population)
        self.results = {}
        self.fit_metrics = {}
        self.fitted_values = {}
        self.predictions = {}
        self.convergence = {}
        self.observed_cumulative = None

    # ------------------------------------------------------------------ helpers
    def _prepare(self, compartments):
        """Extract observation arrays and initial conditions from the compartment table."""
        if compartments is None or len(compartments) < 3:
            raise ValueError("at least 3 days of compartment data are required")
        self.days = len(compartments) - 1
        self.I_obs = compartments["I"].to_numpy(dtype=float)
        self.R_obs = compartments["R"].to_numpy(dtype=float)
        self.E_obs = compartments["E"].to_numpy(dtype=float)
        self.C_obs = self.I_obs + self.R_obs
        self.observed_cumulative = self.C_obs
        self.I0 = max(1, int(round(self.I_obs[0])))
        self.R0 = max(0, int(round(self.R_obs[0])))
        self.E0 = max(0, int(round(self.E_obs[0])))
        if self.I0 + self.R0 + self.E0 >= self.population:
            raise ValueError("initial data exceed the population")
        self.scale_I = max(float(np.max(self.I_obs)), 1.0)
        self.scale_R = max(float(np.max(self.R_obs)), 1.0)
        self.scale_C = max(float(np.max(self.C_obs)), 1.0)

    def _fit(self, residual_function, x0, lower, upper):
        """Run least squares and return (parameters, standard errors, solver message)."""
        result = least_squares(residual_function, x0, bounds=(lower, upper),
                               xtol=self.tolerance, ftol=self.tolerance,
                               gtol=self.tolerance, max_nfev=1000)
        params = np.asarray(result.x, dtype=float)
        residuals = np.asarray(result.fun, dtype=float)
        dof = max(len(residuals) - len(params), 1)
        variance = float(np.sum(residuals ** 2)) / dof
        try:
            cov = np.linalg.pinv(result.jac.T @ result.jac) * variance
            errors = np.sqrt(np.maximum(np.diag(cov), 0.0))
        except (np.linalg.LinAlgError, ValueError):
            errors = np.full(len(params), np.nan)
        return params, errors, result.message

    def _record(self, model, names, params, errors, message, predicted_cumulative):
        """Store fitted values, results, metrics and predictions for one model."""
        pred = np.asarray(predicted_cumulative, dtype=float)
        diff = pred - self.C_obs
        self.fit_metrics[model] = {
            "rmse_cases": math.sqrt(float(np.mean(diff ** 2))),
            "mae_cases": float(np.mean(np.abs(diff))),
        }
        self.predictions[model] = pred
        self.convergence[model] = message
        self.fitted_values[model] = dict(zip(names, [float(v) for v in params]))

    # --------------------------------------------------------------- SI model
    def fit_si(self, compartments):
        """Fit the effective SI transmission rate beta (contact rate fixed at r = 1)."""
        self._prepare(compartments)
        N = self.population
        C0 = max(1, int(round(self.C_obs[0])))

        def residual(p):
            model = SIModel({"N": N, "beta": float(p[0]), "r": 1.0, "S0": N - C0,
                             "I0": C0, "days": self.days, "dt": 1.0})
            S = model.run_simulation()["S"]
            return (N - S - self.C_obs) / self.scale_C

        params, errors, message = self._fit(residual, [0.2], [1e-6], [5.0])
        best = SIModel({"N": N, "beta": float(params[0]), "r": 1.0, "S0": N - C0,
                        "I0": C0, "days": self.days, "dt": 1.0}).run_simulation()
        self._record("SI", ["beta_eff"], params, errors, message, N - best["S"])
        self.results["SI"] = [EstimationResult("beta_eff (r=1)", params[0], errors[0])]
        return self.results["SI"]

    # -------------------------------------------------------------- SIR model
    def fit_sir(self, compartments):
        """Fit beta and gamma of the SIR model to active infected I and recovered R."""
        self._prepare(compartments)
        N = self.population

        def build(p):
            return SIRModel({"N": N, "beta": float(p[0]), "gamma": float(p[1]),
                             "S0": N - self.I0 - self.R0, "I0": self.I0, "R0": self.R0,
                             "days": self.days, "dt": 1.0})

        def residual(p):
            out = build(p).run_simulation()
            return np.concatenate([(out["I"] - self.I_obs) / self.scale_I,
                                   (out["R"] - self.R_obs) / self.scale_R])

        params, errors, message = self._fit(residual, [0.3, 0.1], [1e-6, 1e-6], [5.0, 5.0])
        beta, gamma = float(params[0]), float(params[1])
        r0 = beta / gamma
        rel = math.sqrt((errors[0] / beta) ** 2 + (errors[1] / gamma) ** 2) if beta > 0 and gamma > 0 else float("nan")
        out = build(params).run_simulation()
        self._record("SIR", ["beta", "gamma"], params, errors, message, out["I"] + out["R"])
        self.results["SIR"] = [
            EstimationResult("beta", beta, errors[0]),
            EstimationResult("gamma", gamma, errors[1]),
            EstimationResult("R0 (beta/gamma)", r0, r0 * rel),
        ]
        return self.results["SIR"]

    # ------------------------------------------------------------- SEIR model
    def fit_seir(self, compartments):
        """Fit beta (contact rate fixed at r = 1), sigma and gamma of the SEIR model."""
        self._prepare(compartments)
        N = self.population

        def build(p):
            return SEIRModel({"N": N, "beta": float(p[0]), "sigma": float(p[1]),
                              "gamma": float(p[2]), "r": 1.0, "E0": self.E0, "I0": self.I0,
                              "R0": self.R0, "S0": N - self.E0 - self.I0 - self.R0,
                              "days": self.days, "dt": 1.0})

        def residual(p):
            out = build(p).run_simulation()
            return np.concatenate([(out["I"] - self.I_obs) / self.scale_I,
                                   (out["R"] - self.R_obs) / self.scale_R])

        params, errors, message = self._fit(residual, [0.3, 0.2, 0.1],
                                            [1e-6, 1e-3, 1e-3], [5.0, 5.0, 5.0])
        out = build(params).run_simulation()
        self._record("SEIR", ["beta_eff", "sigma", "gamma"], params, errors, message,
                     out["I"] + out["R"])
        self.results["SEIR"] = [
            EstimationResult("beta_eff (r=1)", params[0], errors[0]),
            EstimationResult("sigma", params[1], errors[1]),
            EstimationResult("gamma", params[2], errors[2]),
        ]
        return self.results["SEIR"]

    def estimate_all(self, compartments):
        """Fit the SI, SIR and SEIR models; returns the dictionary of results."""
        self.fit_si(compartments)
        self.fit_sir(compartments)
        self.fit_seir(compartments)
        return self.results

    def write_report(self, path):
        """Write fitted values, standard errors and fit metrics to a text file."""
        lines = [
            "Parameter estimation results",
            "=" * 60,
            f"Population N = {self.population}",
            f"Estimation method: {self.method}",
            f"Tolerance: {self.tolerance:g}",
            f"Initial conditions (day 0): I0={self.I0}, R0={self.R0}, E0={self.E0}",
            "",
        ]
        for model in ("SI", "SIR", "SEIR"):
            if model not in self.results:
                continue
            lines.append(f"[{model}]")
            lines.append(f"{'parameter':<24}{'fitted_value':>18}{'std_error':>18}")
            for item in self.results[model]:
                lines.append(f"{item.parameterName:<24}{item.fittedValue:>18.6g}"
                             f"{item.estimationError:>18.6g}")
            metrics = self.fit_metrics.get(model, {})
            lines.append(f"RMSE of cumulative cases: {metrics.get('rmse_cases', float('nan')):.2f}")
            lines.append(f"MAE of cumulative cases:  {metrics.get('mae_cases', float('nan')):.2f}")
            lines.append(f"Solver message: {self.convergence.get(model, '')}")
            lines.append("")
        return write_lines(path, lines)
