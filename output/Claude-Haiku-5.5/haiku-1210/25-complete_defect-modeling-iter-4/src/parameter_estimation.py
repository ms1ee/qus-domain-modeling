"""Parameter estimation for the SIR and SEIR models against processed data (PRD 2.2)."""

import logging
from dataclasses import dataclass

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)


@dataclass
class EstimationResult:
    """Fitted value and uncertainty of one model parameter."""

    parameter_name: str
    fitted_value: float
    error: float            # standard error from the Jacobian covariance estimate
    relative_error: float   # error / |fitted value|


class ParameterEstimator:
    """Least-squares fitting of compartmental models to observed I and R series."""

    SUPPORTED_METHODS = ("trf", "dogbox")

    def __init__(self, method="trf", convergence_tolerance=1e-8, max_nfev=2000):
        if method not in self.SUPPORTED_METHODS:
            raise ValueError(f"method must be one of {self.SUPPORTED_METHODS}")
        if convergence_tolerance <= 0:
            raise ValueError("convergence_tolerance must be positive")
        self.method = method
        self.convergence_tolerance = float(convergence_tolerance)
        self.max_nfev = int(max_nfev)

    # ------------------------------------------------------------ simulators
    @staticmethod
    def _simulate_sir(params, time, population, initial):
        beta, gamma = params

        def rhs(_t, y):
            s, i, _r = y
            new = beta * s * i / population
            return [-new, new - gamma * i, gamma * i]

        sol = solve_ivp(rhs, (time[0], time[-1]), initial, t_eval=time,
                        method="LSODA", rtol=1e-6, atol=1e-2)
        if not sol.success or sol.y.shape[1] != time.size:
            return None
        return [sol.y[1], sol.y[2]]

    @staticmethod
    def _simulate_seir(params, time, population, initial):
        beta, sigma, gamma = params

        def rhs(_t, y):
            s, e, i, _r = y
            new = beta * s * i / population
            return [-new, new - sigma * e, sigma * e - gamma * i, gamma * i]

        sol = solve_ivp(rhs, (time[0], time[-1]), initial, t_eval=time,
                        method="LSODA", rtol=1e-6, atol=1e-2)
        if not sol.success or sol.y.shape[1] != time.size:
            return None
        return [sol.y[2], sol.y[3]]

    # ------------------------------------------------------------- fitting
    def _fit(self, simulate, names, guess, lower, upper, observed):
        """Generic least-squares fit. ``observed`` is a list [I, R] of arrays."""
        scales = [max(float(np.max(np.abs(obs))), 1.0) for obs in observed]
        n_obs = sum(len(obs) for obs in observed)

        def residual(params):
            predicted = simulate(params)
            if predicted is None:
                return np.full(n_obs, 1e3)
            return np.concatenate([(p - o) / s for p, o, s in zip(predicted, observed, scales)])

        tol = self.convergence_tolerance
        result = least_squares(residual, np.asarray(guess, dtype=float),
                               bounds=(lower, upper), method=self.method,
                               xtol=tol, ftol=tol, gtol=tol, max_nfev=self.max_nfev)
        fitted = result.x
        predicted = simulate(fitted)
        if predicted is None:
            raise RuntimeError("ODE solver failed at the fitted parameters")

        dof = max(n_obs - len(fitted), 1)
        sigma2 = float(np.sum(result.fun ** 2)) / dof
        normal = result.jac.T @ result.jac
        try:
            covariance = np.linalg.inv(normal) * sigma2
        except np.linalg.LinAlgError:
            covariance = np.linalg.pinv(normal) * sigma2
        errors = np.sqrt(np.clip(np.diag(covariance), 0.0, None))

        estimates = []
        for name, value, error in zip(names, fitted, errors):
            relative = float(error / abs(value)) if value != 0 else float("nan")
            estimates.append(EstimationResult(name, float(value), float(error), relative))
        rmse_i = float(np.sqrt(np.mean((predicted[0] - observed[0]) ** 2)))
        rmse_r = float(np.sqrt(np.mean((predicted[1] - observed[1]) ** 2)))
        return {
            "parameters": estimates,
            "rmse_I": rmse_i,
            "rmse_R": rmse_r,
            "success": bool(result.success),
            "cost": float(result.cost),
            "predicted": {"I": predicted[0], "R": predicted[1]},
            "R0": float(fitted[0] / fitted[-1]),
        }

    def estimate_sir(self, time, observed_i, observed_r, population, initial_state):
        """Fit beta and gamma of the SIR model.

        initial_state is (S0, I0, R0). Returns a dict with the fitted parameters,
        RMSE values, optimizer status and the fitted predictions.
        """
        time = np.asarray(time, dtype=float)
        observed = [np.asarray(observed_i, dtype=float), np.asarray(observed_r, dtype=float)]
        initial = np.asarray(initial_state, dtype=float)
        if len(time) < 3:
            raise ValueError("at least three observations are needed for estimation")

        def simulate(params):
            return self._simulate_sir(params, time, population, initial)

        return self._fit(simulate, ["beta", "gamma"], [0.3, 0.1],
                         [1e-4, 1e-4], [5.0, 2.0], observed)

    def estimate_seir(self, time, observed_i, observed_r, population, initial_state):
        """Fit beta, sigma and gamma of the SEIR model.

        initial_state is (S0, E0, I0, R0). Sigma is weakly identified from I and R only.
        """
        time = np.asarray(time, dtype=float)
        observed = [np.asarray(observed_i, dtype=float), np.asarray(observed_r, dtype=float)]
        initial = np.asarray(initial_state, dtype=float)
        if len(time) < 4:
            raise ValueError("at least four observations are needed for SEIR estimation")

        def simulate(params):
            return self._simulate_seir(params, time, population, initial)

        return self._fit(simulate, ["beta", "sigma", "gamma"], [0.3, 0.2, 0.1],
                         [1e-4, 1e-3, 1e-4], [5.0, 2.0, 2.0], observed)


def write_estimation_report(path, sir_fit, seir_fit):
    """Write fitted values and errors of both models to a text file."""
    lines = ["Parameter estimation results", "=" * 40, ""]
    for title, fit in (("SIR", sir_fit), ("SEIR", seir_fit)):
        lines.append(f"Model: {title}")
        if fit is None:
            lines.append("  estimation failed")
            lines.append("")
            continue
        lines.append(f"  optimizer converged: {fit['success']}")
        lines.append(f"  cost: {fit['cost']:.6g}")
        lines.append(f"  RMSE (I): {fit['rmse_I']:.4f}   RMSE (R): {fit['rmse_R']:.4f}")
        for parameter in fit["parameters"]:
            lines.append(
                f"  {parameter.parameter_name} = {parameter.fitted_value:.6g} "
                f"+/- {parameter.error:.4g} (relative error {parameter.relative_error:.2%})")
        lines.append(f"  basic reproduction number beta/gamma: {fit['R0']:.4f}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return str(path)
