"""Parameter estimation for SI, SIR and SEIR models fitted to processed real data.

Each model is fitted with multi-start bounded least squares (scipy ``least_squares``)
on the observed active infected I and removed R series. Standard errors come
from the Gauss-Newton covariance approximation at the optimum.
"""
import logging

import numpy as np
from scipy.optimize import least_squares

from config import ESTIMATION_DT
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)


class ParameterEstimator:
    """Fit SI, SIR and SEIR models to observed daily compartments."""

    def __init__(self, population, series):
        self.N = float(population)
        if self.N <= 0:
            raise ValueError(f"population must be positive, got {population}")
        for key in ("S", "E", "I", "R"):
            if key not in series:
                raise ValueError(f"series is missing compartment '{key}'")
        self.series = {key: np.asarray(series[key], dtype=float) for key in ("S", "E", "I", "R")}
        lengths = {len(values) for values in self.series.values()}
        if len(lengths) != 1:
            raise ValueError("compartment series must all have the same length")
        self.days = lengths.pop() - 1
        if self.days < 2:
            raise ValueError("at least three daily observations are required for fitting")

        self.I_obs = self.series["I"]
        self.R_obs = self.series["R"]
        self.I0 = max(float(self.I_obs[0]), 1.0)
        self.R0 = min(max(float(self.R_obs[0]), 0.0), self.N - self.I0)
        self.E0 = min(max(float(self.series["E"][0]), 0.0), self.N - self.I0 - self.R0)
        self.scale_I = max(float(np.max(np.abs(self.I_obs))), 1.0)
        self.scale_R = max(float(np.max(np.abs(self.R_obs))), 1.0)

    # -------------------------------------------------------------- predictors
    def predict_si(self, params):
        """SI model prediction for parameters (beta,)."""
        model = SIModel({
            "N": self.N, "beta": float(params[0]), "r": 1.0,
            "S0": self.N - self.I0, "I0": self.I0,
            "days": self.days, "dt": ESTIMATION_DT,
        })
        return model.run_simulation()

    def predict_sir(self, params):
        """SIR model prediction for parameters (beta, gamma)."""
        model = SIRModel({
            "N": self.N, "beta": float(params[0]), "gamma": float(params[1]),
            "S0": self.N - self.I0 - self.R0, "I0": self.I0, "R0": self.R0,
            "days": self.days, "dt": ESTIMATION_DT,
        })
        return model.run_simulation()

    def predict_seir(self, params):
        """SEIR model prediction for parameters (beta_eff = beta*r, sigma, gamma)."""
        model = SEIRModel({
            "N": self.N, "beta": float(params[0]), "r": 1.0,
            "sigma": float(params[1]), "gamma": float(params[2]),
            "S0": self.N - self.E0 - self.I0 - self.R0,
            "E0": self.E0, "I0": self.I0, "R0": self.R0,
            "days": self.days, "dt": ESTIMATION_DT,
        })
        return model.run_simulation()

    # ----------------------------------------------------------------- fitting
    def _fit(self, name, predict, targets, lower, upper, starts, param_names):
        """Multi-start least-squares fit returning estimates, errors and metrics."""
        def residual(params):
            prediction = predict(params)
            return np.concatenate(
                [(prediction[key] - observed) / scale for key, observed, scale in targets]
            )

        best = None
        for start in starts:
            try:
                result = least_squares(
                    residual,
                    np.asarray(start, dtype=float),
                    bounds=(np.asarray(lower, float), np.asarray(upper, float)),
                    method="trf",
                    max_nfev=300,
                )
            except (ValueError, ArithmeticError) as exc:
                logger.warning("%s fit from start %s failed: %s", name, start, exc)
                continue
            if best is None or result.cost < best.cost:
                best = result
        if best is None:
            raise RuntimeError(f"{name} parameter estimation failed for all starting points")

        dof = max(best.fun.size - best.x.size, 1)
        sigma2 = 2.0 * best.cost / dof
        covariance = np.linalg.pinv(best.jac.T @ best.jac) * sigma2
        std_errors = np.sqrt(np.clip(np.diag(covariance), 0.0, None))

        fitted = predict(best.x)
        rmse = {}
        mae = {}
        for key, observed, _ in targets:
            diff = fitted[key] - observed
            rmse[key] = float(np.sqrt(np.mean(diff ** 2)))
            mae[key] = float(np.mean(np.abs(diff)))

        logger.info("%s fit: %s", name, dict(zip(param_names, np.round(best.x, 6))))
        return {
            "model": name,
            "parameter_names": list(param_names),
            "estimates": {p: float(v) for p, v in zip(param_names, best.x)},
            "std_errors": {p: float(v) for p, v in zip(param_names, std_errors)},
            "rmse": rmse,
            "mae": mae,
            "cost": float(best.cost),
            "converged": bool(best.success),
            "message": str(best.message),
            "prediction": fitted,
            "derived": {},
        }

    def fit_si(self):
        """Fit the SI transmission rate beta (I series only)."""
        targets = [("I", self.I_obs, self.scale_I)]
        return self._fit(
            "SI", self.predict_si, targets,
            lower=[1e-6], upper=[5.0],
            starts=[[0.05], [0.5], [1.0]],
            param_names=["beta"],
        )

    def fit_sir(self):
        """Fit beta and gamma of the SIR model to I and R."""
        targets = [("I", self.I_obs, self.scale_I), ("R", self.R_obs, self.scale_R)]
        result = self._fit(
            "SIR", self.predict_sir, targets,
            lower=[1e-6, 1e-6], upper=[5.0, 2.0],
            starts=[[0.3, 0.1], [0.1, 0.05], [0.5, 0.2]],
            param_names=["beta", "gamma"],
        )
        gamma = result["estimates"]["gamma"]
        result["derived"]["R0"] = result["estimates"]["beta"] / gamma if gamma > 0 else float("nan")
        return result

    def fit_seir(self):
        """Fit beta_eff, sigma and gamma of the SEIR model to I and R."""
        targets = [("I", self.I_obs, self.scale_I), ("R", self.R_obs, self.scale_R)]
        result = self._fit(
            "SEIR", self.predict_seir, targets,
            lower=[1e-6, 1e-3, 1e-3], upper=[10.0, 2.0, 2.0],
            starts=[[0.5, 0.2, 0.1], [1.0, 0.3, 0.2], [0.3, 0.1, 0.05]],
            param_names=["beta_eff", "sigma", "gamma"],
        )
        gamma = result["estimates"]["gamma"]
        result["derived"]["R0"] = result["estimates"]["beta_eff"] / gamma if gamma > 0 else float("nan")
        return result

    def fit_all(self):
        """Fit all three models; a failed fit is stored as None and logged."""
        results = {}
        for name, method in (("SI", self.fit_si), ("SIR", self.fit_sir), ("SEIR", self.fit_seir)):
            try:
                results[name] = method()
            except (RuntimeError, ValueError) as exc:
                logger.error("%s parameter estimation failed: %s", name, exc)
                results[name] = None
        return results


def write_estimation_report(path, results, population, days):
    """Write parameter estimates, standard errors, 95% CIs and error metrics."""
    lines = [
        "Parameter estimation results",
        f"population N = {population:.0f}",
        f"observation days = {days}",
        "",
    ]
    for name in ("SI", "SIR", "SEIR"):
        res = results.get(name)
        if res is None:
            lines.append(f"[{name}] not available (fit failed)")
            lines.append("")
            continue
        lines.append(f"[{name}]")
        for param in res["parameter_names"]:
            estimate = res["estimates"][param]
            error = res["std_errors"][param]
            low = estimate - 1.96 * error
            high = estimate + 1.96 * error
            lines.append(
                f"  {param} = {estimate:.6g} (standard error {error:.3g}; "
                f"95% CI [{low:.6g}, {high:.6g}])"
            )
        for key, value in res["derived"].items():
            lines.append(f"  {key} = {value:.4f}")
        for key in res["rmse"]:
            lines.append(
                f"  {key}: RMSE = {res['rmse'][key]:.4f}, MAE = {res['mae'][key]:.4f}"
            )
        lines.append(f"  cost = {res['cost']:.6g}; converged = {res['converged']} ({res['message']})")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
