"""Parameter estimation for SI, SIR and SEIR models fitted to Hubei data.

Models are fitted with an effective contact rate: the contact-rate factor
r is fixed to 1 so that the fitted beta is the effective transmission rate.
"""

import logging
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)

PENALTY = 1e3


def _scale(values):
    """Scale used to normalise residuals so each variable has equal weight."""
    return max(float(np.max(np.abs(values))), 1.0)


def _metrics(observed, predicted):
    diff = np.asarray(predicted, dtype=float) - np.asarray(observed,
                                                           dtype=float)
    return {"RMSE": float(np.sqrt(np.mean(diff ** 2))),
            "MAE": float(np.mean(np.abs(diff)))}


class ParameterEstimator:
    """Least-squares fitting of compartment models to processed data."""

    def __init__(self, daily, population):
        if daily is None or len(daily) < 3:
            raise ValueError("at least three days of data are required")
        self.population = float(population)
        if self.population <= 0:
            raise ValueError("population must be positive")
        self.E_obs = daily["E"].to_numpy(dtype=float)
        self.I_obs = daily["I"].to_numpy(dtype=float)
        self.R_obs = daily["R"].to_numpy(dtype=float)
        self.days = len(self.I_obs) - 1
        self.E0 = float(self.E_obs[0])
        self.I0 = float(self.I_obs[0])
        self.R0 = float(self.R_obs[0])
        if self.E0 + self.I0 + self.R0 >= self.population:
            raise ValueError("initial compartments exceed the population")

    def _fit(self, residual, x0, lower, upper, names):
        """Run bounded least squares and compute approximate std errors."""
        lower = np.asarray(lower, dtype=float)
        upper = np.asarray(upper, dtype=float)
        x0 = np.clip(np.asarray(x0, dtype=float), lower + 1e-6,
                     upper - 1e-6)
        try:
            result = least_squares(residual, x0, bounds=(lower, upper))
        except (ValueError, FloatingPointError, RuntimeError) as exc:
            logger.error("Parameter fit failed: %s", exc)
            return None
        jac = result.jac
        dof = max(len(result.fun) - len(x0), 1)
        s2 = 2.0 * result.cost / dof
        try:
            cov = np.linalg.pinv(jac.T @ jac) * s2
            std = np.sqrt(np.clip(np.diag(cov), 0.0, None))
        except np.linalg.LinAlgError:
            std = np.full(len(x0), np.nan)
        return {
            "params": {n: float(v) for n, v in zip(names, result.x)},
            "std_errors": {n: float(s) for n, s in zip(names, std)},
            "success": bool(result.success),
            "message": str(result.message),
            "cost": float(result.cost),
        }

    def _finish(self, fit, prediction, observed):
        """Attach predictions and fit metrics to a fit result."""
        fit["prediction"] = prediction
        fit["fit_metrics"] = {
            var: _metrics(observed[var], prediction[var])
            for var in prediction if var in observed
        }
        return fit

    def fit_si(self, initial_beta=0.2):
        """Fit the SI model to the active case series I."""
        n_pop, i0 = self.population, self.I0

        def simulate(beta):
            cfg = {"N": n_pop, "beta": beta, "r": 1.0, "S0": n_pop - i0,
                   "I0": i0, "days": self.days, "dt": 1.0}
            return SIModel(cfg).run_simulation()

        def residual(p):
            try:
                sim = simulate(p[0])
            except ValueError:
                return np.full(self.days + 1, PENALTY)
            return (sim["I"] - self.I_obs) / _scale(self.I_obs)

        fit = self._fit(residual, [initial_beta], [0.0], [10.0], ["beta"])
        if fit is None:
            return None
        sim = simulate(fit["params"]["beta"])
        return self._finish(fit, {"I": sim["I"]}, {"I": self.I_obs})

    def fit_sir(self, initial=(0.3, 0.1)):
        """Fit beta and gamma of the SIR model to I and R."""
        n_pop, i0, r0 = self.population, self.I0, self.R0

        def simulate(beta, gamma):
            cfg = {"N": n_pop, "beta": beta, "gamma": gamma, "I0": i0,
                   "R0": r0, "days": self.days, "dt": 1.0}
            return SIRModel(cfg).run_simulation()

        def residual(p):
            try:
                sim = simulate(p[0], p[1])
            except ValueError:
                return np.full(2 * (self.days + 1), PENALTY)
            return np.concatenate([
                (sim["I"] - self.I_obs) / _scale(self.I_obs),
                (sim["R"] - self.R_obs) / _scale(self.R_obs)])

        fit = self._fit(residual, initial, [0.0, 1e-4], [5.0, 5.0],
                        ["beta", "gamma"])
        if fit is None:
            return None
        beta = fit["params"]["beta"]
        gamma = fit["params"]["gamma"]
        fit["R0"] = beta / gamma
        sim = simulate(beta, gamma)
        return self._finish(fit, {"I": sim["I"], "R": sim["R"]},
                            {"I": self.I_obs, "R": self.R_obs})

    def fit_seir(self, initial=(0.3, 0.2, 0.1)):
        """Fit beta, sigma and gamma of the SEIR model to E, I and R."""
        n_pop = self.population
        e0, i0, r0 = self.E0, self.I0, self.R0

        def simulate(beta, sigma, gamma):
            cfg = {"N": n_pop, "beta": beta, "sigma": sigma,
                   "gamma": gamma, "r": 1.0, "E0": e0, "I0": i0,
                   "R0": r0, "S0": n_pop - e0 - i0 - r0,
                   "days": self.days, "dt": 1.0,
                   "infectiousness_E": 0.0}
            return SEIRModel(cfg).run_simulation()

        def residual(p):
            try:
                sim = simulate(p[0], p[1], p[2])
            except ValueError:
                return np.full(3 * (self.days + 1), PENALTY)
            return np.concatenate([
                (sim["E"] - self.E_obs) / _scale(self.E_obs),
                (sim["I"] - self.I_obs) / _scale(self.I_obs),
                (sim["R"] - self.R_obs) / _scale(self.R_obs)])

        fit = self._fit(residual, initial, [0.0, 1e-3, 1e-4],
                        [5.0, 5.0, 5.0], ["beta", "sigma", "gamma"])
        if fit is None:
            return None
        p = fit["params"]
        fit["R0"] = p["beta"] / p["gamma"]
        sim = simulate(p["beta"], p["sigma"], p["gamma"])
        return self._finish(fit, {"E": sim["E"], "I": sim["I"],
                                  "R": sim["R"]},
                            {"E": self.E_obs, "I": self.I_obs,
                             "R": self.R_obs})


def write_estimation_report(estimates, path):
    """Write fitted parameters, standard errors and fit metrics to a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Parameter estimation results (Hubei COVID-19 data)", "=" * 60,
             "Note: r is fixed to 1, so beta is the effective transmission "
             "rate.", ""]
    for name, fit in estimates.items():
        lines.append(f"Model: {name}")
        if fit is None:
            lines.append("  Fit failed; see log for details.")
            lines.append("")
            continue
        for param, value in fit["params"].items():
            err = fit["std_errors"].get(param, float("nan"))
            lines.append(f"  {param} = {value:.6f} +/- {err:.6f}")
        if "R0" in fit:
            lines.append(f"  R0 (beta/gamma) = {fit['R0']:.4f}")
        lines.append(f"  converged = {fit['success']} ({fit['message']})")
        lines.append(f"  cost = {fit['cost']:.6g}")
        for var, metrics in fit["fit_metrics"].items():
            lines.append(f"  {var}: RMSE = {metrics['RMSE']:.2f}, "
                         f"MAE = {metrics['MAE']:.2f}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
