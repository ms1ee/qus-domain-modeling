"""Parameter estimation for the SI, SIR and SEIR models fitted to Hubei data."""

import logging
import os

import numpy as np
from scipy.optimize import least_squares, minimize

from models.si_model import SIModel
from models.sir_model import SIRModel
from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)

PENALTY = 1e3                       # residual value for infeasible parameter vectors
ALGORITHMS = ("least_squares", "nelder_mead")


class ParameterEstimate:
    """One fitted parameter with its standard error."""

    def __init__(self, parameter_name, fitted_value, error):
        self.parameter_name = parameter_name
        self.fitted_value = float(fitted_value)
        self.error = float(error)


class ParameterEstimation:
    """Outcome of fitting one model to observed data."""

    def __init__(self, model_name, algorithm, converged):
        self.model_name = model_name
        self.algorithm = algorithm
        self.converged = bool(converged)
        self.estimates = []
        self.target = ""
        self.observed = None
        self.predicted = None
        self.sse = float("nan")
        self.rmse = float("nan")
        self.fixed_parameters = {}
        self.basic_reproduction_number = None


class ParameterEstimator:
    """Fits SI, SIR and SEIR models with least squares and Nelder-Mead.

    `observed` must contain equal-length daily arrays with keys:
    "I" (active infected), "R" (removed), "E" (exposed) and "cumulative" (confirmed).
    """

    def __init__(self, population, observed):
        self.N = int(population)
        if self.N <= 0:
            raise ValueError("population must be positive")
        self.observed = {k: np.asarray(v, dtype=float) for k, v in observed.items()}
        lengths = {len(v) for v in self.observed.values()}
        if len(lengths) != 1:
            raise ValueError("observed series must all have the same length")
        self.n_points = lengths.pop()
        if self.n_points < 3:
            raise ValueError("at least three observations are required")
        for key, values in self.observed.items():
            if not np.all(np.isfinite(values)):
                raise ValueError(f"observed series {key} contains non-finite values")
        self.days = self.n_points - 1

    # ------------------------------------------------------------------ core
    def _optimise(self, residual_fn, x0, lower, upper):
        """Run every algorithm and keep the parameter vector with the lowest SSE."""
        best = None
        for algorithm in ALGORITHMS:
            try:
                if algorithm == "least_squares":
                    res = least_squares(residual_fn, x0, bounds=(lower, upper),
                                        method="trf", x_scale="jac", max_nfev=500)
                    theta, converged = res.x, bool(res.success)
                else:
                    def objective(th):
                        return float(np.sum(residual_fn(np.clip(th, lower, upper)) ** 2))
                    res = minimize(objective, x0, method="Nelder-Mead",
                                   options={"maxiter": 800, "xatol": 1e-7, "fatol": 1e-10})
                    theta, converged = np.clip(res.x, lower, upper), bool(res.success)
            except Exception as exc:  # a failing algorithm must not abort the others
                logger.warning("Estimation with %s failed: %s", algorithm, exc)
                continue
            sse = float(np.sum(residual_fn(theta) ** 2))
            logger.info("Estimation with %s: SSE=%.6g theta=%s", algorithm, sse, theta)
            if best is None or sse < best[2]:
                best = (algorithm, np.asarray(theta, float), sse, converged)
        if best is None:
            raise RuntimeError("no estimation algorithm produced a result")
        return best

    @staticmethod
    def _standard_errors(residual_fn, theta):
        """Standard errors from the finite-difference Jacobian at the optimum."""
        r0 = residual_fn(theta)
        m, p = len(r0), len(theta)
        jac = np.empty((m, p))
        for j in range(p):
            h = 1e-6 * max(abs(theta[j]), 1e-4)
            up, down = theta.copy(), theta.copy()
            up[j] += h
            down[j] -= h
            jac[:, j] = (residual_fn(up) - residual_fn(down)) / (2.0 * h)
        dof = max(m - p, 1)
        s2 = float(np.sum(r0 ** 2)) / dof
        cov = s2 * np.linalg.pinv(jac.T @ jac)
        return np.sqrt(np.clip(np.diag(cov), 0.0, None))

    def _fit(self, model_name, names, x0, lower, upper, residual_fn, predict_fn, target, fixed):
        """Common fitting pipeline shared by all models."""
        algorithm, theta, sse, converged = self._optimise(
            residual_fn, np.asarray(x0, float), np.asarray(lower, float), np.asarray(upper, float))
        errors = self._standard_errors(residual_fn, theta)
        result = ParameterEstimation(model_name, algorithm, converged)
        result.estimates = [ParameterEstimate(n, v, e) for n, v, e in zip(names, theta, errors)]
        observed = self.observed[target].copy()
        predicted = np.asarray(predict_fn(theta), dtype=float)
        result.target = target
        result.observed = observed
        result.predicted = predicted
        result.sse = sse
        result.rmse = float(np.sqrt(np.mean((predicted - observed) ** 2)))
        result.fixed_parameters = dict(fixed)
        return result

    # ------------------------------------------------------------ SIR model
    def fit_sir(self):
        """Fit transmission (beta) and recovery (gamma) rates of the SIR model."""
        i_obs, r_obs = self.observed["I"], self.observed["R"]
        i0 = max(float(i_obs[0]), 1.0)
        r0 = max(float(r_obs[0]), 0.0)
        s0 = self.N - i0 - r0
        scale = 1.0 / max(1.0, float(np.max(i_obs) + np.max(r_obs)))

        def simulate(theta):
            cfg = {"N": self.N, "beta": theta[0], "gamma": theta[1], "S0": s0,
                   "I0": i0, "R0": r0, "days": self.days, "dt": 1.0}
            return SIRModel(cfg).run_simulation()

        def residual(theta):
            try:
                sim = simulate(theta)
            except (ValueError, RuntimeError):
                return np.full(2 * self.n_points, PENALTY)
            return np.concatenate([sim["I"] - i_obs, sim["R"] - r_obs]) * scale

        result = self._fit("SIR", ["beta", "gamma"], [0.2, 0.1], [1e-6, 1e-6], [5.0, 5.0],
                           residual, lambda th: simulate(th)["I"], "I",
                           {"N": self.N, "I0": i0, "R0": r0})
        beta, gamma = result.estimates[0].fitted_value, result.estimates[1].fitted_value
        result.basic_reproduction_number = beta / gamma if gamma > 0 else float("nan")
        return result

    # ----------------------------------------------------------- SEIR model
    def fit_seir(self):
        """Fit the effective transmission (beta*r with r=1), sigma and gamma of SEIR."""
        for key in ("E", "I", "R"):
            if key not in self.observed:
                raise KeyError(f"SEIR fitting needs the observed series {key!r}")
        e_obs, i_obs, r_obs = self.observed["E"], self.observed["I"], self.observed["R"]
        e0 = max(float(e_obs[0]), 0.0)
        i0 = max(float(i_obs[0]), 1.0)
        r0 = max(float(r_obs[0]), 0.0)
        s0 = self.N - e0 - i0 - r0
        scale = 1.0 / max(1.0, float(np.max(i_obs) + np.max(r_obs)))

        def simulate(theta):
            cfg = {"N": self.N, "beta": theta[0], "r": 1.0, "sigma": theta[1],
                   "gamma": theta[2], "S0": s0, "E0": e0, "I0": i0, "R0": r0,
                   "days": self.days, "dt": 1.0, "latent_infectious": False}
            return SEIRModel(cfg).run_simulation()

        def residual(theta):
            try:
                sim = simulate(theta)
            except (ValueError, RuntimeError):
                return np.full(2 * self.n_points, PENALTY)
            return np.concatenate([sim["I"] - i_obs, sim["R"] - r_obs]) * scale

        result = self._fit("SEIR", ["beta_eff", "sigma", "gamma"], [0.5, 0.2, 0.1],
                           [1e-6, 0.01, 1e-6], [10.0, 2.0, 5.0], residual,
                           lambda th: simulate(th)["I"], "I",
                           {"N": self.N, "r": 1.0, "E0": e0, "I0": i0, "R0": r0})
        beta, gamma = result.estimates[0].fitted_value, result.estimates[2].fitted_value
        result.basic_reproduction_number = beta / gamma if gamma > 0 else float("nan")
        return result

    # ------------------------------------------------------------- SI model
    def fit_si(self):
        """Fit the effective contact rate of the SI model to cumulative confirmed cases."""
        cum = self.observed["cumulative"]
        i0 = max(float(cum[0]), 1.0)
        s0 = self.N - i0
        scale = 1.0 / max(1.0, float(np.max(cum)))

        def simulate(theta):
            cfg = {"N": self.N, "beta": theta[0], "r": 1.0, "S0": s0, "I0": i0,
                   "days": self.days, "dt": 1.0}
            return SIModel(cfg).run_simulation()

        def residual(theta):
            try:
                sim = simulate(theta)
            except (ValueError, RuntimeError):
                return np.full(self.n_points, PENALTY)
            return (sim["I"] - cum) * scale

        return self._fit("SI", ["beta_eff"], [0.5], [1e-6], [10.0], residual,
                         lambda th: simulate(th)["I"], "cumulative",
                         {"N": self.N, "r": 1.0, "I0": i0})


def write_estimation_report(path, results, population):
    """Write fitted values, standard errors and fit statistics to a text file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = ["Parameter estimation results",
             f"Population N = {population}",
             "Data: Hubei Province COVID-19 daily compartments (see data_processing)",
             "Errors are standard errors (+/-) from the Jacobian at the optimum.", ""]
    for res in results:
        lines.append(f"Model: {res.model_name}")
        lines.append(f"Algorithm: {res.algorithm}")
        lines.append(f"Converged: {res.converged}")
        lines.append(f"Target series: {res.target}")
        lines.append(f"SSE: {res.sse:.6g}")
        lines.append(f"RMSE: {res.rmse:.4f}")
        for est in res.estimates:
            lines.append(f"  {est.parameter_name} = {est.fitted_value:.6f} "
                         f"+/- {est.error:.6f}")
        if res.basic_reproduction_number is not None:
            lines.append(f"  R0 (beta/gamma) = {res.basic_reproduction_number:.4f}")
        for key, value in res.fixed_parameters.items():
            lines.append(f"  fixed {key} = {value}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path
