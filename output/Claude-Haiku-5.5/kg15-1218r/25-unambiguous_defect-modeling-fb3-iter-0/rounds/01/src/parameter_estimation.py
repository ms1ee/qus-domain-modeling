"""Parameter estimation for SI, SIR and SEIR models fitted to observed data.

The residuals are computed by running the project's own model classes, so the
fitted curves are exactly the simulated curves. Two algorithms are available:
    * "least_squares": scipy.optimize.least_squares (trust-region reflective)
    * "nelder_mead":   scipy.optimize.minimize with Nelder-Mead on the sum of squares
Standard errors come from the numerical Jacobian at the optimum.
"""

import logging
from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares, minimize

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from report import write_text_file

logger = logging.getLogger(__name__)

PENALTY = 1e3
FIT_DT = 0.1
SI_CONTACT_RATE = 10.0
SEIR_CONTACT_RATE = 20.0


@dataclass
class EstimationResult:
    """A fitted parameter with its standard error."""

    parameter_name: str
    fitted_value: float
    error: float


class ParameterEstimator:
    """Generic bounded least-squares parameter estimator."""

    ALGORITHMS = ("least_squares", "nelder_mead")

    def __init__(self, algorithm="least_squares", max_iterations=200):
        if algorithm not in self.ALGORITHMS:
            raise ValueError(f"algorithm must be one of {self.ALGORITHMS}, got {algorithm!r}")
        if int(max_iterations) <= 0:
            raise ValueError("max_iterations must be positive")
        self.algorithm = algorithm
        self.max_iterations = int(max_iterations)

    def estimate(self, residual_fn, initial, lower, upper, names):
        """Minimise the residuals and return a list of EstimationResult."""
        lower = np.asarray(lower, dtype=float)
        upper = np.asarray(upper, dtype=float)
        eps = 1e-9 * (upper - lower)
        x0 = np.clip(np.asarray(initial, dtype=float), lower + eps, upper - eps)

        if self.algorithm == "least_squares":
            solution = least_squares(residual_fn, x0, bounds=(lower, upper),
                                     max_nfev=self.max_iterations)
            x = np.asarray(solution.x, dtype=float)
        else:
            def objective(p):
                r = residual_fn(np.clip(p, lower, upper))
                return float(np.dot(r, r))

            solution = minimize(objective, x0, method="Nelder-Mead",
                                options={"maxiter": self.max_iterations,
                                         "xatol": 1e-10, "fatol": 1e-14})
            x = np.clip(np.asarray(solution.x, dtype=float), lower, upper)

        errors = self._standard_errors(residual_fn, x, lower, upper)
        return [
            EstimationResult(name, float(value), float(err))
            for name, value, err in zip(names, x, errors)
        ]

    @staticmethod
    def _standard_errors(residual_fn, x, lower, upper):
        """Approximate standard errors from the numerical Jacobian of the residuals."""
        base = residual_fn(x)
        m, p = base.size, x.size
        jac = np.empty((m, p))
        for i in range(p):
            h = 1e-6 * max(1.0, abs(x[i]))
            xp = x.copy()
            xm = x.copy()
            xp[i] = min(x[i] + h, upper[i])
            xm[i] = max(x[i] - h, lower[i])
            denom = xp[i] - xm[i]
            if denom == 0:
                jac[:, i] = np.nan
            else:
                jac[:, i] = (residual_fn(xp) - residual_fn(xm)) / denom
        dof = max(m - p, 1)
        s2 = float(np.dot(base, base)) / dof
        try:
            cov = s2 * np.linalg.pinv(jac.T @ jac)
            return np.sqrt(np.clip(np.diag(cov), 0.0, None))
        except (np.linalg.LinAlgError, ValueError):
            logger.warning("Could not compute standard errors; reporting NaN")
            return np.full(p, np.nan)


# ----------------------------------------------------------------- residuals
def _safe_scale(values):
    return max(float(np.max(np.abs(values))), 1.0)


def _sir_residual_fn(S_obs, I_obs, R_obs, N):
    days = len(I_obs) - 1
    scale_i = _safe_scale(I_obs)
    scale_r = _safe_scale(R_obs)

    def residuals(params):
        beta, gamma = params
        try:
            pred = SIRModel({
                "N": N, "beta": float(beta), "gamma": float(gamma),
                "S0": float(S_obs[0]), "I0": float(I_obs[0]), "R0": float(R_obs[0]),
                "days": days, "dt": FIT_DT,
            }).run_simulation()
        except ValueError:
            return np.full(2 * (days + 1), PENALTY)
        return np.concatenate([(pred["I"] - I_obs) / scale_i, (pred["R"] - R_obs) / scale_r])

    return residuals


def _seir_residual_fn(S_obs, E_obs, I_obs, R_obs, N):
    days = len(I_obs) - 1
    scale_i = _safe_scale(I_obs)
    scale_r = _safe_scale(R_obs)

    def residuals(params):
        beta, sigma, gamma = params
        try:
            pred = SEIRModel({
                "N": N, "beta": float(beta), "sigma": float(sigma), "gamma": float(gamma),
                "r": SEIR_CONTACT_RATE, "S0": float(S_obs[0]), "E0": float(E_obs[0]),
                "I0": float(I_obs[0]), "R0": float(R_obs[0]),
                "days": days, "dt": FIT_DT, "latent_infectiousness": False,
            }).run_simulation()
        except ValueError:
            return np.full(2 * (days + 1), PENALTY)
        return np.concatenate([(pred["I"] - I_obs) / scale_i, (pred["R"] - R_obs) / scale_r])

    return residuals


def _si_residual_fn(S_obs, I_obs, N):
    days = len(I_obs) - 1
    scale_i = _safe_scale(I_obs)

    def residuals(params):
        beta = float(params[0])
        try:
            pred = SIModel({
                "N": N, "beta": beta, "r": SI_CONTACT_RATE,
                "S0": float(S_obs[0]), "I0": float(I_obs[0]),
                "days": days, "dt": FIT_DT,
            }).run_simulation()
        except ValueError:
            return np.full(days + 1, PENALTY)
        return (pred["I"] - I_obs) / scale_i

    return residuals


def _check_series_length(*arrays):
    lengths = {len(a) for a in arrays}
    if len(lengths) != 1:
        raise ValueError("observed series must have equal lengths")
    if lengths.pop() < 2:
        raise ValueError("at least two observations are required for fitting")


# ------------------------------------------------------------------ fitting
def fit_si(S_obs, I_obs, N, estimator):
    """Fit the SI transmission rate beta (contact rate fixed at SI_CONTACT_RATE)."""
    S_obs = np.asarray(S_obs, dtype=float)
    I_obs = np.asarray(I_obs, dtype=float)
    _check_series_length(S_obs, I_obs)
    residuals = _si_residual_fn(S_obs, I_obs, N)
    return estimator.estimate(residuals, [0.01], [1e-7], [1.0], ["beta"])


def fit_sir(S_obs, I_obs, R_obs, N, estimator):
    """Fit beta and gamma of the SIR model to observed active (I) and removed (R) cases."""
    S_obs = np.asarray(S_obs, dtype=float)
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    _check_series_length(S_obs, I_obs, R_obs)
    residuals = _sir_residual_fn(S_obs, I_obs, R_obs, N)
    return estimator.estimate(residuals, [0.3, 0.1], [1e-6, 1e-4], [5.0, 2.0],
                              ["beta", "gamma"])


def fit_seir(S_obs, E_obs, I_obs, R_obs, N, estimator):
    """Fit beta, sigma and gamma of the SEIR model to observed I and R."""
    S_obs = np.asarray(S_obs, dtype=float)
    E_obs = np.asarray(E_obs, dtype=float)
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    _check_series_length(S_obs, E_obs, I_obs, R_obs)
    residuals = _seir_residual_fn(S_obs, E_obs, I_obs, R_obs, N)
    return estimator.estimate(residuals, [0.3, 0.2, 0.1], [1e-6, 1e-4, 1e-4], [5.0, 2.0, 2.0],
                              ["beta", "sigma", "gamma"])


def simulate_fitted_model(model_name, params, S0, E0, I0, R0, N, days):
    """Simulate a model with fitted parameters and return its infectious curve I.

    model_name: "SI", "SIR" or "SEIR"; params: {name: fitted value}.
    """
    if model_name == "SI":
        result = SIModel({"N": N, "beta": params["beta"], "r": SI_CONTACT_RATE,
                          "S0": S0, "I0": I0, "days": days, "dt": FIT_DT}).run_simulation()
    elif model_name == "SIR":
        result = SIRModel({"N": N, "beta": params["beta"], "gamma": params["gamma"],
                           "S0": S0, "I0": I0, "R0": R0, "days": days,
                           "dt": FIT_DT}).run_simulation()
    elif model_name == "SEIR":
        result = SEIRModel({"N": N, "beta": params["beta"], "sigma": params["sigma"],
                            "gamma": params["gamma"], "r": SEIR_CONTACT_RATE, "S0": S0,
                            "E0": E0, "I0": I0, "R0": R0, "days": days,
                            "dt": FIT_DT}).run_simulation()
    else:
        raise ValueError(f"unknown model {model_name!r}")
    return np.asarray(result["I"], dtype=float)


def write_estimation_report(path, estimates, algorithm):
    """Write fitted parameters and standard errors to a text file."""
    lines = [
        "Parameter estimation results",
        f"Algorithm: {algorithm}",
        "",
        f"{'model':<8}{'parameter':<12}{'fitted_value':>18}{'std_error':>16}",
    ]
    for model_name, results in estimates.items():
        if not results:
            lines.append(f"{model_name:<8}  (estimation failed)")
            continue
        for item in results:
            lines.append(f"{model_name:<8}{item.parameter_name:<12}"
                         f"{item.fitted_value:>18.6g}{item.error:>16.6g}")
    lines.append("")
    lines.append("Derived quantities:")
    for model_name, results in estimates.items():
        values = {r.parameter_name: r.fitted_value for r in results}
        if model_name == "SIR" and {"beta", "gamma"}.issubset(values) and values["gamma"] > 0:
            lines.append(f"  SIR R0 = beta/gamma = {values['beta'] / values['gamma']:.4f}")
        if model_name == "SEIR" and {"beta", "gamma"}.issubset(values) and values["gamma"] > 0:
            lines.append(f"  SEIR R0 = beta*r/gamma = "
                         f"{values['beta'] * SEIR_CONTACT_RATE / values['gamma']:.4f}")
    write_text_file(path, "\n".join(lines) + "\n")
    return path
