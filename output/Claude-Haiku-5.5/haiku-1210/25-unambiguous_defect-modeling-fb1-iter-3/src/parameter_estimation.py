"""Least-squares parameter estimation for the SIR and SEIR models."""

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import least_squares

from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from utils import get_logger, write_lines

logger = get_logger(__name__)


@dataclass
class ParameterEstimate:
    """A fitted parameter with its asymptotic standard error."""

    parameter_name: str
    fitted_value: float
    error: float


@dataclass
class FitResult:
    """Outcome of fitting one model to the observed series."""

    model_name: str
    estimates: list = field(default_factory=list)
    predicted_I: np.ndarray = None
    predicted_R: np.ndarray = None
    rmse: float = float("nan")
    converged: bool = False
    message: str = ""
    extra: dict = field(default_factory=dict)


class ParameterEstimator:
    """Fit SIR and SEIR models to the processed I and R series."""

    DT = 0.1

    def __init__(self, processed, population):
        """Create the estimator.

        processed: DataFrame with columns E, I, R (one row per day);
        population: total population N.
        """
        for column in ("E", "I", "R"):
            if column not in processed.columns:
                raise ValueError(f"processed data lacks column '{column}'")
        self.N = float(population)
        self.I_obs = processed["I"].to_numpy(dtype=float)
        self.R_obs = processed["R"].to_numpy(dtype=float)
        self.E_obs = processed["E"].to_numpy(dtype=float)
        self.n = int(self.I_obs.size)
        if self.n < 3:
            raise ValueError("at least 3 observations are required for fitting")
        self.days = self.n - 1
        self.I0 = max(float(self.I_obs[0]), 1.0)
        self.R0 = float(self.R_obs[0])
        self.E0 = float(self.E_obs[0])
        self.scale = max(float(self.I_obs.max()), float(self.R_obs.max()), 1.0)

    def observed(self):
        """Observed series used for fitting and evaluation."""
        return {"I": self.I_obs.copy(), "R": self.R_obs.copy()}

    def persistence_baseline(self):
        """Naive forecast: tomorrow equals today (used as a reference model)."""
        result = {}
        for key, series in (("I", self.I_obs), ("R", self.R_obs)):
            pred = np.empty_like(series)
            pred[0] = series[0]
            pred[1:] = series[:-1]
            result[key] = pred
        return result

    def fit_sir(self):
        """Estimate beta and gamma of the SIR model (R0 = beta / gamma)."""
        def simulate(params):
            beta, gamma = params
            cfg = {"N": self.N, "beta": beta, "gamma": gamma,
                   "S0": self.N - self.I0 - self.R0, "I0": self.I0, "R0": self.R0,
                   "days": self.days, "dt": self.DT}
            return SIRModel(cfg).run_simulation()

        def extra(params):
            return {"R0 (beta/gamma)": params[0] / params[1]}

        return self._fit("SIR", ["beta", "gamma"], [0.2, 0.1],
                         [1e-6, 1e-4], [5.0, 5.0], simulate, extra)

    def fit_seir(self):
        """Estimate beta_effective (= beta * contact_rate with contact_rate=1), sigma, gamma."""
        def simulate(params):
            beta, sigma, gamma = params
            cfg = {"N": self.N, "beta": beta, "sigma": sigma, "gamma": gamma,
                   "contact_rate": 1.0,
                   "S0": self.N - self.E0 - self.I0 - self.R0,
                   "E0": self.E0, "I0": self.I0, "R0": self.R0,
                   "days": self.days, "dt": self.DT}
            return SEIRModel(cfg).run_simulation()

        def extra(params):
            return {"R0 (beta_effective/gamma)": params[0] / params[2]}

        return self._fit("SEIR", ["beta_effective", "sigma", "gamma"], [0.3, 0.2, 0.1],
                         [1e-6, 1e-3, 1e-4], [5.0, 5.0, 5.0], simulate, extra)

    def _fit(self, model_name, names, x0, lower, upper, simulate, extra_fn):
        """Generic bounded least-squares fit on the normalised I and R residuals."""
        def residuals(params):
            try:
                sim = simulate(params)
            except ValueError:
                return np.full(2 * self.n, 1e3)
            return np.concatenate([(sim["I"] - self.I_obs) / self.scale,
                                   (sim["R"] - self.R_obs) / self.scale])

        try:
            solution = least_squares(residuals, np.asarray(x0, dtype=float),
                                     bounds=(lower, upper), x_scale="jac", max_nfev=400)
        except (ValueError, np.linalg.LinAlgError) as exc:
            logger.error("%s fit failed: %s", model_name, exc)
            return FitResult(model_name=model_name, message=str(exc))
        try:
            sim = simulate(solution.x)
        except ValueError as exc:
            logger.error("%s fit produced invalid parameters: %s", model_name, exc)
            return FitResult(model_name=model_name, message=str(exc))
        errors = _standard_errors(solution)
        residual_all = np.concatenate([sim["I"] - self.I_obs, sim["R"] - self.R_obs])
        rmse = float(np.sqrt(np.mean(residual_all ** 2)))
        estimates = [ParameterEstimate(name, float(value), float(err))
                     for name, value, err in zip(names, solution.x, errors)]
        logger.info("%s fit: %s, RMSE=%.4g", model_name,
                    ", ".join(f"{e.parameter_name}={e.fitted_value:.4g}" for e in estimates), rmse)
        return FitResult(
            model_name=model_name,
            estimates=estimates,
            predicted_I=sim["I"],
            predicted_R=sim["R"],
            rmse=rmse,
            converged=bool(solution.success),
            message=str(solution.message),
            extra=extra_fn(solution.x),
        )


def _standard_errors(solution):
    """Asymptotic standard errors from the Jacobian of the least-squares problem."""
    jac = solution.jac
    m, p = jac.shape
    dof = max(m - p, 1)
    variance = 2.0 * solution.cost / dof
    normal = jac.T @ jac
    try:
        cov = np.linalg.inv(normal)
    except np.linalg.LinAlgError:
        cov = np.linalg.pinv(normal)
    return np.sqrt(np.abs(np.diag(cov)) * variance)


def save_parameter_estimates(path, fits, estimator):
    """Write output/results/parameter_estimation.txt."""
    lines = [
        "Parameter estimation results (bounded least squares on processed Hubei data)",
        f"Observations: {estimator.n} days",
        f"Population N: {estimator.N:.0f}",
        "Fitted series: I (active infectious cases) and R (deaths + recovered)",
        "Error: asymptotic standard error from the least-squares Jacobian",
        "",
    ]
    for fit in fits:
        lines.append(f"Model: {fit.model_name}")
        if not fit.estimates:
            lines.append(f"  fit failed: {fit.message}")
        else:
            lines.append(f"  converged: {fit.converged}")
            for est in fit.estimates:
                lines.append(f"  {est.parameter_name} = {est.fitted_value:.6g} "
                             f"(error {est.error:.3g})")
            for key, value in fit.extra.items():
                lines.append(f"  {key} = {value:.6g}")
            lines.append(f"  RMSE (I and R) = {fit.rmse:.4g}")
        lines.append("")
    return write_lines(path, lines)
