"""Parameter estimation for the SIR and SEIR models fitted to real data.

Parameters are estimated by non-linear least squares (scipy trust-region
reflective method) on the normalised residuals of the observed daily
compartments. Standard errors come from the Jacobian at the optimum:
    cov = s^2 * (J^T J)^-1,   s^2 = SSR / (n - p).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Sequence, Union

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

from models.base import check_time_step
from models.seir_model import SEIRModel
from models.sir_model import SIRModel


@dataclass
class EstimationResult:
    """A single fitted parameter with its standard error."""

    parameter_name: str
    fitted_value: float
    error: float


@dataclass
class FitResult:
    """Outcome of fitting one model."""

    model: str
    estimates: List[EstimationResult] = field(default_factory=list)
    converged: bool = False
    normalized_rmse: float = float("nan")
    message: str = ""

    @property
    def params(self) -> Dict[str, float]:
        """Fitted values keyed by parameter name."""
        return {item.parameter_name: item.fitted_value for item in self.estimates}

    @property
    def errors(self) -> Dict[str, float]:
        """Standard errors keyed by parameter name."""
        return {item.parameter_name: item.error for item in self.estimates}


class ParameterEstimation:
    """Fits SIR and SEIR parameters to observed daily S, E, I, R series."""

    METHOD = "scipy.optimize.least_squares (trf) on normalised I, R (and E for SEIR) residuals"

    def __init__(self, observed: pd.DataFrame, population: int, dt: float = 0.1) -> None:
        """Create the estimator.

        Args:
            observed: DataFrame with columns E, I, R (one row per day).
            population: total population N.
            dt: integration step used by the models (days).

        Raises:
            ValueError: if the data or the population are unusable.
        """
        if not isinstance(observed, pd.DataFrame):
            raise ValueError("observed data must be a pandas DataFrame")
        missing = [column for column in ("E", "I", "R") if column not in observed.columns]
        if missing:
            raise ValueError(f"observed data is missing columns {missing}")
        if len(observed) < 5:
            raise ValueError("at least 5 observations are required for parameter estimation")
        if population <= 0:
            raise ValueError("population must be positive")
        self.observed = observed.reset_index(drop=True)
        self.population = int(population)
        self.dt = check_time_step(dt)
        self.method = self.METHOD
        self.converged = False
        self.fits: Dict[str, FitResult] = {}

    @property
    def days(self) -> int:
        """Number of simulated days (observations minus one)."""
        return len(self.observed) - 1

    def _initial_conditions(self) -> Dict[str, float]:
        """Initial compartments taken from the first observation.

        Raises:
            ValueError: if the initial compartments exceed the population.
        """
        e0 = max(float(self.observed["E"].iloc[0]), 0.0)
        i0 = max(float(self.observed["I"].iloc[0]), 1.0)
        r0 = max(float(self.observed["R"].iloc[0]), 0.0)
        s0 = self.population - e0 - i0 - r0
        if s0 < 0:
            raise ValueError("initial compartments exceed the population")
        return {"S0": s0, "E0": e0, "I0": i0, "R0": r0}

    def simulate_sir(self, beta: float, gamma: float) -> Dict[str, np.ndarray]:
        """Simulate the SIR model on the observation days with given parameters."""
        init = self._initial_conditions()
        cfg = {
            "N": self.population,
            "beta": beta,
            "gamma": gamma,
            "S0": init["S0"],
            "I0": init["I0"],
            "R0": init["R0"],
            "days": self.days,
            "dt": self.dt,
        }
        return SIRModel(cfg).run_simulation()

    def simulate_seir(self, beta: float, sigma: float, gamma: float) -> Dict[str, np.ndarray]:
        """Simulate the SEIR model on the observation days with given parameters."""
        init = self._initial_conditions()
        cfg = {
            "N": self.population,
            "beta": beta,
            "sigma": sigma,
            "gamma": gamma,
            "S0": init["S0"],
            "E0": init["E0"],
            "I0": init["I0"],
            "R0": init["R0"],
            "days": self.days,
            "dt": self.dt,
        }
        return SEIRModel(cfg).run_simulation()

    def _least_squares(
        self,
        model_name: str,
        residual_fn,
        initial_guess: Sequence[float],
        lower: Sequence[float],
        upper: Sequence[float],
        names: Sequence[str],
    ) -> FitResult:
        """Run the optimiser and derive parameter standard errors.

        Raises:
            ValueError: if the optimiser cannot be run with the given inputs.
        """
        x0 = np.asarray(initial_guess, dtype=float)
        if x0.size != len(names):
            raise ValueError("initial guess size does not match parameter names")
        try:
            solution = least_squares(
                residual_fn,
                x0,
                bounds=(np.asarray(lower, float), np.asarray(upper, float)),
                method="trf",
                x_scale="jac",
                max_nfev=500,
            )
        except (ValueError, FloatingPointError) as exc:
            raise ValueError(f"{model_name} fitting failed: {exc}") from exc

        params = solution.x
        resid = solution.fun
        dof = max(resid.size - params.size, 1)
        s_squared = float(np.sum(resid ** 2)) / dof
        try:
            cov = np.linalg.pinv(solution.jac.T @ solution.jac) * s_squared
            errors = np.sqrt(np.clip(np.diag(cov), 0.0, None))
        except (np.linalg.LinAlgError, ValueError):
            errors = np.full(params.size, np.nan)

        estimates = [
            EstimationResult(name, float(value), float(error))
            for name, value, error in zip(names, params, errors)
        ]
        fit = FitResult(
            model=model_name,
            estimates=estimates,
            converged=bool(solution.success),
            normalized_rmse=float(np.sqrt(np.mean(resid ** 2))),
            message=str(solution.message),
        )
        return fit

    def fit_sir(self, initial_guess: Sequence[float] = (0.3, 0.1)) -> FitResult:
        """Estimate beta and gamma of the SIR model from observed I and R.

        Raises:
            ValueError: if the fit cannot be performed.
        """
        obs_i = self.observed["I"].to_numpy(dtype=float)
        obs_r = self.observed["R"].to_numpy(dtype=float)
        scale = max(float(np.max(obs_i)), float(np.max(obs_r)), 1.0)

        def residuals(params: np.ndarray) -> np.ndarray:
            sim = self.simulate_sir(params[0], params[1])
            return np.concatenate(((sim["I"] - obs_i) / scale, (sim["R"] - obs_r) / scale))

        fit = self._least_squares(
            "SIR", residuals, initial_guess,
            lower=(1e-6, 1e-6), upper=(5.0, 5.0), names=("beta", "gamma"),
        )
        self.fits["SIR"] = fit
        self._update_convergence()
        return fit

    def fit_seir(self, initial_guess: Sequence[float] = (0.3, 0.2, 0.1)) -> FitResult:
        """Estimate beta, sigma and gamma of the SEIR model from observed E, I and R.

        Raises:
            ValueError: if the fit cannot be performed.
        """
        obs_e = self.observed["E"].to_numpy(dtype=float)
        obs_i = self.observed["I"].to_numpy(dtype=float)
        obs_r = self.observed["R"].to_numpy(dtype=float)
        scale = max(float(np.max(obs_i)), float(np.max(obs_r)), float(np.max(obs_e)), 1.0)

        def residuals(params: np.ndarray) -> np.ndarray:
            sim = self.simulate_seir(params[0], params[1], params[2])
            return np.concatenate((
                (sim["E"] - obs_e) / scale,
                (sim["I"] - obs_i) / scale,
                (sim["R"] - obs_r) / scale,
            ))

        fit = self._least_squares(
            "SEIR", residuals, initial_guess,
            lower=(1e-6, 1e-6, 1e-6), upper=(5.0, 5.0, 5.0),
            names=("beta", "sigma", "gamma"),
        )
        self.fits["SEIR"] = fit
        self._update_convergence()
        return fit

    def _update_convergence(self) -> None:
        """Set the overall convergence flag from all fits performed so far."""
        self.converged = bool(self.fits) and all(f.converged for f in self.fits.values())

    def write_results(self, path: Union[str, Path]) -> Path:
        """Write fitted parameters and errors to a text file.

        Raises:
            ValueError: if no model has been fitted.
            OSError: if the file cannot be written.
        """
        if not self.fits:
            raise ValueError("no fitted models to write")
        lines = [
            "Parameter estimation results (Hubei Province COVID-19 data)",
            f"Method: {self.method}",
            f"Observations: {len(self.observed)} days",
            f"Population N: {self.population}",
            f"Integration step dt: {self.dt}",
            f"Overall convergence: {self.converged}",
            "Errors are standard errors from the Jacobian at the optimum.",
            "",
        ]
        for name in ("SIR", "SEIR"):
            if name not in self.fits:
                continue
            fit = self.fits[name]
            lines.append(f"[{name}]")
            lines.append(f"converged: {fit.converged}")
            lines.append(f"message: {fit.message}")
            lines.append(f"normalized_rmse: {fit.normalized_rmse:.6g}")
            lines.append("parameter\tfitted_value\terror")
            for item in fit.estimates:
                lines.append(f"{item.parameter_name}\t{item.fitted_value:.6g}\t{item.error:.6g}")
            if "beta" in fit.params and "gamma" in fit.params and fit.params["gamma"] > 0:
                r0 = fit.params["beta"] / fit.params["gamma"]
                lines.append(f"R0 (beta/gamma)\t{r0:.6g}\t-")
            lines.append("")
        target = Path(path)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        except OSError as exc:
            raise OSError(f"cannot write {target}: {exc}") from exc
        return target
