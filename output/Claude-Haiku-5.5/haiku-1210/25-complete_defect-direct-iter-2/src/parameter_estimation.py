"""Parameter estimation for the SI, SIR and SEIR models.

Models are fitted to observed daily active infectious counts I(t) and removed
counts R(t) by nonlinear least squares (scipy.optimize.least_squares with box
bounds and several starting points). The first ``train_fraction`` of the data
is used for fitting; the remaining days form a holdout set for prediction
accuracy assessment.
"""

import logging

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

from metrics import evaluate_prediction

logger = logging.getLogger(__name__)

PARAMETER_SPECS = {
    "SI": {
        "names": ("beta_eff",),
        "lower": (1e-6,),
        "upper": (5.0,),
        "starts": ((0.05,), (0.2,), (0.5,)),
        "fields": ("I",),
    },
    "SIR": {
        "names": ("beta", "gamma"),
        "lower": (1e-6, 1e-6),
        "upper": (5.0, 5.0),
        "starts": ((0.2, 0.05), (0.5, 0.1), (1.0, 0.2)),
        "fields": ("I", "R"),
    },
    "SEIR": {
        "names": ("beta", "sigma", "gamma"),
        "lower": (1e-6, 1e-6, 1e-6),
        "upper": (5.0, 5.0, 5.0),
        "starts": ((0.3, 0.2, 0.1), (0.6, 0.3, 0.2), (1.0, 0.5, 0.2)),
        "fields": ("I", "R"),
    },
}

FAILURE_RESIDUAL = 1e3


class ParameterEstimator:
    """Fit compartmental models to observed epidemic series."""

    def __init__(self, population, I_obs, R_obs, E_obs=None, train_fraction=0.8):
        """Create the estimator.

        Args:
            population: total population N.
            I_obs: observed active infectious counts per day.
            R_obs: observed removed counts per day.
            E_obs: optional exposed counts per day (used for initial conditions).
            train_fraction: fraction of days used for fitting, in (0, 1].

        Raises:
            ValueError: on inconsistent or invalid inputs.
        """
        if population is None or not population > 0:
            raise ValueError("population must be positive")
        self.N = float(population)
        self.I_obs = np.asarray(I_obs, dtype=float).ravel()
        self.R_obs = np.asarray(R_obs, dtype=float).ravel()
        if E_obs is None:
            self.E_obs = np.zeros_like(self.I_obs)
        else:
            self.E_obs = np.asarray(E_obs, dtype=float).ravel()
        n = self.I_obs.size
        if self.R_obs.size != n or self.E_obs.size != n:
            raise ValueError("observed series must have equal lengths")
        if n < 5:
            raise ValueError("at least 5 observations are required")
        for name, arr in (("I", self.I_obs), ("R", self.R_obs), ("E", self.E_obs)):
            if not np.all(np.isfinite(arr)):
                raise ValueError(f"observed series {name} contains non-finite values")
        if not 0.0 < train_fraction <= 1.0:
            raise ValueError("train_fraction must lie in (0, 1]")
        self.n = n
        self.n_train = min(n, max(3, int(round(train_fraction * n))))
        self.t_grid = np.arange(n, dtype=float)
        self.I0 = float(self.I_obs[0])
        self.R0 = float(self.R_obs[0])
        self.E0 = float(self.E_obs[0])
        self.scale_I = max(float(np.max(np.abs(self.I_obs))), 1.0)
        self.scale_R = max(float(np.max(np.abs(self.R_obs))), 1.0)

    def _system(self, model, p):
        """Return (rhs, initial_state, index_map) for the given model and parameters."""
        N, I0, R0, E0 = self.N, self.I0, self.R0, self.E0
        if model == "SI":
            k = p[0]

            def rhs_si(_t, y):
                s, i = y
                new = k * s * i / N
                return [-new, new]

            return rhs_si, [N - I0, I0], {"I": 1}
        if model == "SIR":
            beta, gamma = p

            def rhs_sir(_t, y):
                s, i, _r = y
                new = beta * s * i / N
                return [-new, new - gamma * i, gamma * i]

            return rhs_sir, [N - I0 - R0, I0, R0], {"I": 1, "R": 2}
        if model == "SEIR":
            beta, sigma, gamma = p

            def rhs_seir(_t, y):
                s, e, i, _r = y
                new = beta * s * i / N
                return [-new, new - sigma * e, sigma * e - gamma * i, gamma * i]

            return rhs_seir, [N - I0 - R0 - E0, E0, I0, R0], {"I": 2, "R": 3}
        raise ValueError(f"unknown model '{model}'")

    def _simulate(self, model, p):
        """Simulate the model on the observation grid.

        Returns:
            dict of arrays keyed by "I" (and "R" where applicable), or None if
            the integration fails.
        """
        rhs, y0, index = self._system(model, p)
        try:
            sol = solve_ivp(
                rhs, (0.0, float(self.n - 1)), y0, t_eval=self.t_grid,
                method="LSODA", rtol=1e-6, atol=1e-3,
            )
        except Exception as exc:  # solver failures are treated as bad parameters
            logger.debug("integration failed for %s at %s: %s", model, p, exc)
            return None
        if not sol.success or sol.y.shape[1] != self.n or not np.all(np.isfinite(sol.y)):
            return None
        return {name: sol.y[idx] for name, idx in index.items()}

    def _residuals(self, p, model):
        """Scaled residuals over the training window for the chosen fields."""
        fields = PARAMETER_SPECS[model]["fields"]
        nt = self.n_train
        sim = self._simulate(model, p)
        if sim is None:
            return np.full(nt * len(fields), FAILURE_RESIDUAL)
        parts = []
        if "I" in fields:
            parts.append((sim["I"][:nt] - self.I_obs[:nt]) / self.scale_I)
        if "R" in fields:
            parts.append((sim["R"][:nt] - self.R_obs[:nt]) / self.scale_R)
        return np.concatenate(parts)

    def fit(self, model):
        """Estimate the parameters of one model.

        Args:
            model: "SI", "SIR" or "SEIR".

        Returns:
            dict with keys: model, parameters (name -> value), standard_errors
            (name -> SE), R0_basic (SIR/SEIR only), cost, success, message,
            n_train, n_total, train and test (metric dicts), fitted (arrays).

        Raises:
            ValueError: for an unknown model.
            RuntimeError: if every starting point fails.
        """
        if model not in PARAMETER_SPECS:
            raise ValueError(f"unknown model '{model}'")
        spec = PARAMETER_SPECS[model]
        lower = np.array(spec["lower"], dtype=float)
        upper = np.array(spec["upper"], dtype=float)
        best = None
        for start in spec["starts"]:
            x0 = np.clip(np.array(start, dtype=float), lower, upper)
            try:
                outcome = least_squares(
                    self._residuals, x0, bounds=(lower, upper), args=(model,),
                    x_scale="jac", max_nfev=400,
                )
            except (ValueError, RuntimeError) as exc:
                logger.warning("start %s failed for %s: %s", start, model, exc)
                continue
            if best is None or outcome.cost < best.cost:
                best = outcome
        if best is None:
            raise RuntimeError(f"parameter estimation failed for {model}")

        params = np.asarray(best.x, dtype=float)
        jac = np.asarray(best.jac, dtype=float)
        dof = max(best.fun.size - params.size, 1)
        s2 = 2.0 * best.cost / dof
        normal = jac.T @ jac
        try:
            covariance = np.linalg.inv(normal) * s2
        except np.linalg.LinAlgError:
            covariance = np.linalg.pinv(normal) * s2
        std_errors = np.sqrt(np.abs(np.diag(covariance)))

        simulation = self._simulate(model, params)
        if simulation is None:
            simulation = {field: np.full(self.n, np.nan) for field in spec["fields"]}
        nt = self.n_train
        train = evaluate_prediction(self.I_obs[:nt], simulation["I"][:nt])
        test = evaluate_prediction(self.I_obs[nt:], simulation["I"][nt:])
        names = spec["names"]
        result = {
            "model": model,
            "parameters": {name: float(v) for name, v in zip(names, params)},
            "standard_errors": {name: float(v) for name, v in zip(names, std_errors)},
            "cost": float(best.cost),
            "success": bool(best.success),
            "message": str(best.message),
            "n_train": nt,
            "n_total": self.n,
            "train": train,
            "test": test,
            "fitted": {key: np.asarray(val, dtype=float) for key, val in simulation.items()},
        }
        values = result["parameters"]
        if model in ("SIR", "SEIR") and values["gamma"] > 0:
            result["R0_basic"] = values["beta"] / values["gamma"]
        return result

    def fit_all(self):
        """Fit every model in PARAMETER_SPECS; failed models are omitted.

        Returns:
            dict mapping model name to its fit result.
        """
        results = {}
        for model in PARAMETER_SPECS:
            try:
                results[model] = self.fit(model)
            except Exception as exc:  # keep the other models usable
                logger.error("fitting %s failed: %s", model, exc)
        return results


def write_parameter_report(fits, path, population, n_train, n_total, dates=None):
    """Write the parameter estimation results to a text file.

    Args:
        fits: dict returned by ParameterEstimator.fit_all().
        path: output file path.
        population: total population used for fitting.
        n_train: number of training days.
        n_total: number of observed days.
        dates: optional (first_date, last_date) strings.
    """
    lines = [
        "Parameter estimation results (Hubei Province COVID-19 data)",
        "=" * 60,
        f"Population N: {population:,.0f}",
        f"Observations: {n_total} days; training window {n_train} days; "
        f"holdout {n_total - n_train} days",
    ]
    if dates and dates[0]:
        lines.append(f"Date range: {dates[0]} to {dates[1]}")
    lines.append("Fitted series: active infectious I(t) and removed R(t).")
    lines.append("")
    for model in PARAMETER_SPECS:
        if model not in fits:
            lines.append(f"[{model}] estimation failed")
            lines.append("")
            continue
        fit = fits[model]
        lines.append(f"[{model}]")
        for name, value in fit["parameters"].items():
            se = fit["standard_errors"][name]
            lines.append(f"  {name} = {value:.6g}  (standard error {se:.3g})")
        if "R0_basic" in fit:
            lines.append(f"  R0 = beta/gamma = {fit['R0_basic']:.4f}")
        lines.append(f"  least-squares cost = {fit['cost']:.6g}; converged = {fit['success']}")
        tr, te = fit["train"], fit["test"]
        lines.append(f"  training: MSE = {tr['MSE']:.6g}, MAE = {tr['MAE']:.6g}, "
                     f"RMSE = {tr['RMSE']:.6g}, R2 = {tr['R2']:.4f}")
        lines.append(f"  holdout : MSE = {te['MSE']:.6g}, MAE = {te['MAE']:.6g}, "
                     f"RMSE = {te['RMSE']:.6g}, R2 = {te['R2']:.4f}")
        lines.append("")
    import os
    directory = os.path.dirname(os.path.abspath(os.fspath(path)))
    os.makedirs(directory, exist_ok=True)
    with open(os.fspath(path), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return os.fspath(path)
