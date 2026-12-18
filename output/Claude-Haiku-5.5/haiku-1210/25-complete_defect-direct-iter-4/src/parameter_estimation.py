"""Parameter estimation for SI, SIR and SEIR models against observed data.

The models are fitted by nonlinear least squares (scipy.optimize.least_squares
with bounds) to the daily active infectious counts I and, for SIR/SEIR, the
removed counts R. Standard errors come from the Gauss-Newton covariance
estimate s^2 (J^T J)^-1.
"""

from __future__ import annotations

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

LOWER_BOUND = 1e-8
UPPER_BOUND = 10.0


def _si_rhs(y, t, beta_eff, population):
    """SI right-hand side; beta_eff is beta * r."""
    S, I = y
    infection = beta_eff * S * I / population
    return [-infection, infection]


def _sir_rhs(y, t, beta, gamma, population):
    """SIR right-hand side."""
    S, I, R = y
    infection = beta * S * I / population
    return [-infection, infection - gamma * I, gamma * I]


def _seir_rhs(y, t, beta, sigma, gamma, population):
    """SEIR right-hand side."""
    S, E, I, R = y
    infection = beta * S * I / population
    return [-infection, infection - sigma * E, sigma * E - gamma * I,
            gamma * I]


class ParameterEstimator:
    """Fit epidemic models to daily compartment data."""

    def __init__(self, observed: dict, population: float):
        """Create the estimator.

        Args:
            observed: dict with numpy arrays "S", "E", "I", "R" (daily values,
                equal length, at least 5 days).
            population: Total population N.

        Raises:
            ValueError: On missing keys, length mismatch or invalid population.
        """
        if population is None or not population > 0:
            raise ValueError("population must be positive")
        for key in ("S", "E", "I", "R"):
            if key not in observed:
                raise ValueError(f"observed data lacks key '{key}'")
        self.observed = {k: np.asarray(v, dtype=float)
                         for k, v in observed.items()}
        lengths = {len(v) for v in self.observed.values()}
        if len(lengths) != 1:
            raise ValueError("observed arrays must have equal length")
        n_obs = lengths.pop()
        if n_obs < 5:
            raise ValueError("at least 5 observations are required")
        if not all(np.all(np.isfinite(v)) for v in self.observed.values()):
            raise ValueError("observed data contain non-finite values")
        self.N = float(population)
        self.time = np.arange(n_obs, dtype=float)

    def _fit(self, name, rhs, y0, param_names, x0, cols, target, i_col):
        """Generic least-squares fit of an ODE model.

        Args:
            name: Model name used in the result.
            rhs: ODE right-hand side with signature (y, t, *params, N).
            y0: Initial state vector.
            param_names: Names of the fitted parameters.
            x0: Initial parameter guess.
            cols: Indices of the state variables that are fitted.
            target: Observed values, shape (n_obs, len(cols)).
            i_col: Index of the infectious state variable.

        Returns:
            dict with fitted parameters, standard errors, error metrics,
            R^2, convergence flag and predicted infectious counts.
        """
        scale = float(np.max(np.abs(target))) or 1.0
        n_params = len(param_names)

        def residuals(p):
            sol = odeint(rhs, y0, self.time, args=(*p, self.N))
            pred = sol[:, cols]
            if not np.all(np.isfinite(pred)):
                return np.full(target.size, 1e3)
            return ((pred - target) / scale).ravel()

        try:
            result = least_squares(
                residuals, np.asarray(x0, float),
                bounds=(np.full(n_params, LOWER_BOUND),
                        np.full(n_params, UPPER_BOUND)),
                x_scale="jac", method="trf")
        except Exception as exc:  # pylint: disable=broad-except
            raise ValueError(f"{name} fit failed: {exc}") from exc

        params = result.x
        dof = max(result.fun.size - n_params, 1)
        s2 = float(np.sum(result.fun ** 2)) / dof
        try:
            cov = np.linalg.pinv(result.jac.T @ result.jac) * s2
            std_err = np.sqrt(np.maximum(np.diag(cov), 0.0))
        except np.linalg.LinAlgError:
            std_err = np.full(n_params, np.nan)

        sol = odeint(rhs, y0, self.time, args=(*params, self.N))
        pred = sol[:, cols]
        err = pred - target
        ss_res = float(np.sum(err ** 2))
        ss_tot = float(np.sum((target - target.mean(axis=0)) ** 2))
        r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")
        return {
            "model": name,
            "param_names": list(param_names),
            "params": {n: float(v) for n, v in zip(param_names, params)},
            "std_errors": {n: float(v) for n, v in zip(param_names, std_err)},
            "mse": float(np.mean(err ** 2)),
            "rmse": float(np.sqrt(np.mean(err ** 2))),
            "mae": float(np.mean(np.abs(err))),
            "r2": float(r2),
            "success": bool(result.success),
            "predicted_I": sol[:, i_col].copy(),
            "predicted": sol,
            "R0": self._r0(name, params, param_names),
        }

    @staticmethod
    def _r0(name, params, param_names):
        """Basic reproduction number for SIR/SEIR fits (NaN otherwise)."""
        if name == "SI":
            return float("nan")
        values = dict(zip(param_names, params))
        return float(values["beta"] / values["gamma"])

    def fit_si(self) -> dict:
        """Fit the SI model (effective contact rate beta_eff = beta * r)."""
        y0 = [self.observed["S"][0], self.observed["I"][0]]
        target = self.observed["I"].reshape(-1, 1)
        return self._fit("SI", _si_rhs, y0, ["beta_eff"], [0.1],
                         cols=[1], target=target, i_col=1)

    def fit_sir(self) -> dict:
        """Fit the SIR model (beta, gamma) to I and R."""
        y0 = [self.observed["S"][0], self.observed["I"][0],
              self.observed["R"][0]]
        target = np.column_stack([self.observed["I"], self.observed["R"]])
        return self._fit("SIR", _sir_rhs, y0, ["beta", "gamma"], [0.3, 0.1],
                         cols=[1, 2], target=target, i_col=1)

    def fit_seir(self) -> dict:
        """Fit the SEIR model (beta, sigma, gamma) to I and R."""
        y0 = [self.observed["S"][0], self.observed["E"][0],
              self.observed["I"][0], self.observed["R"][0]]
        target = np.column_stack([self.observed["I"], self.observed["R"]])
        return self._fit("SEIR", _seir_rhs, y0,
                         ["beta", "sigma", "gamma"], [0.3, 0.2, 0.1],
                         cols=[2, 3], target=target, i_col=2)

    def fit_all(self) -> dict:
        """Fit SI, SIR and SEIR; a failed model is reported as None.

        Returns:
            dict mapping "SI", "SIR", "SEIR" to result dicts (or None).
        """
        fits = {}
        for key, method in (("SI", self.fit_si), ("SIR", self.fit_sir),
                            ("SEIR", self.fit_seir)):
            try:
                fits[key] = method()
            except ValueError:
                fits[key] = None
        return fits
