"""Parameter estimation for the SIR and SEIR models fitted to processed real data.

Two algorithms are available (scipy least squares and Nelder-Mead). Both are
run for each model and the fit with the smallest RMSE is reported.
"""

import logging
from dataclasses import dataclass

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares, minimize

LOGGER = logging.getLogger("epidemic_project.estimation")

PENALTY = 1e6


@dataclass
class EstimationResult:
    """A fitted parameter with its standard error."""

    parameter_name: str
    fitted_value: float
    error: float


class ParameterEstimator:
    """Fits model parameters to observations by minimising residuals."""

    METHODS = ("least_squares", "nelder-mead")

    def __init__(self, method="least_squares", max_iterations=1000, tolerance=1e-8):
        if method not in self.METHODS:
            raise ValueError(f"unknown estimation method {method!r}")
        if int(max_iterations) < 1:
            raise ValueError("max_iterations must be at least 1")
        if float(tolerance) <= 0:
            raise ValueError("tolerance must be positive")
        self.method = method
        self.max_iterations = int(max_iterations)
        self.tolerance = float(tolerance)

    @staticmethod
    def _numerical_jacobian(residual_fn, x, rel_step=1e-4):
        """Forward-difference Jacobian of the residual vector."""
        f0 = residual_fn(x)
        jac = np.zeros((f0.size, x.size))
        for j in range(x.size):
            step = rel_step * max(abs(x[j]), 1e-3)
            x_step = x.copy()
            x_step[j] += step
            jac[:, j] = (residual_fn(x_step) - f0) / step
        return jac

    @staticmethod
    def _standard_errors(jac, residual):
        """Standard errors from the covariance estimate s^2 (J^T J)^-1."""
        m, n = jac.shape
        dof = max(m - n, 1)
        s2 = float(np.sum(residual ** 2)) / dof
        try:
            cov = s2 * np.linalg.pinv(jac.T @ jac)
            errors = np.sqrt(np.maximum(np.diag(cov), 0.0))
        except (np.linalg.LinAlgError, ValueError):
            errors = np.full(n, np.nan)
        return errors

    def fit(self, residual_fn, x0, bounds, names):
        """Fit parameters.

        Parameters
        ----------
        residual_fn : callable
            Maps a parameter vector to a residual vector.
        x0 : sequence of float
            Starting values.
        bounds : tuple of arrays
            (lower, upper) bounds.
        names : sequence of str
            Parameter names.

        Returns
        -------
        dict
            "method", "x" (fitted vector), "parameters" (list of EstimationResult),
            "rmse", "success", "message".
        """
        lower, upper = (np.asarray(b, dtype=float) for b in bounds)
        x0 = np.clip(np.asarray(x0, dtype=float), lower, upper)
        if self.method == "least_squares":
            res = least_squares(residual_fn, x0, bounds=(lower, upper),
                                max_nfev=self.max_iterations, xtol=self.tolerance,
                                ftol=self.tolerance, gtol=self.tolerance)
            x, success, message = res.x, bool(res.success), str(res.message)
        else:
            def objective(p):
                r = residual_fn(p)
                return float(np.dot(r, r))
            res = minimize(objective, x0, method="Nelder-Mead",
                           bounds=list(zip(lower, upper)),
                           options={"maxiter": self.max_iterations,
                                    "maxfev": 2 * self.max_iterations,
                                    "xatol": self.tolerance, "fatol": self.tolerance})
            x, success, message = res.x, bool(res.success), str(res.message)

        residual = residual_fn(x)
        rmse = float(np.sqrt(np.mean(residual ** 2)))
        errors = self._standard_errors(self._numerical_jacobian(residual_fn, x), residual)
        parameters = [EstimationResult(name, float(value), float(err))
                      for name, value, err in zip(names, x, errors)]
        return {"method": self.method, "x": x, "parameters": parameters,
                "rmse": rmse, "success": success, "message": message}


def _integrate(rhs, y0, n_points):
    """Solve an ODE on daily grid 0..n_points-1; return None if it fails."""
    t_eval = np.arange(n_points, dtype=float)
    try:
        sol = solve_ivp(rhs, (0.0, float(n_points - 1)), y0, t_eval=t_eval,
                        method="LSODA", rtol=1e-8, atol=1e-8)
    except (ValueError, FloatingPointError, ArithmeticError):
        return None
    if not sol.success or sol.y.shape[1] != n_points or not np.all(np.isfinite(sol.y)):
        return None
    return sol.y


def _sir_simulator(population, i0, r0, n_points):
    """Return simulate(params) -> array [S, I, R] or None, for SIR with params [beta, gamma]."""
    def simulate(params):
        beta, gamma = params

        def rhs(_, y):
            s, i, _r = y
            infection = beta * s * i / population
            return [-infection, infection - gamma * i, gamma * i]

        return _integrate(rhs, [population - i0 - r0, i0, r0], n_points)
    return simulate


def _seir_simulator(population, e0, i0, r0, n_points):
    """Return simulate(params) -> array [S, E, I, R] or None, params [beta_eff, sigma, gamma]."""
    def simulate(params):
        beta, sigma, gamma = params

        def rhs(_, y):
            s, e, i, _r = y
            infection = beta * s * i / population
            return [-infection, infection - sigma * e, sigma * e - gamma * i, gamma * i]

        return _integrate(rhs, [population - e0 - i0 - r0, e0, i0, r0], n_points)
    return simulate


def _residual_factory(simulate, observed, scales, n_points):
    """Build residual_fn(params) from a simulator and observation dictionary.

    ``observed`` maps a compartment index in the simulator output to its data.
    """
    def residual(params):
        sol = simulate(params)
        if sol is None:
            return np.full(n_points * len(observed), PENALTY)
        parts = []
        for index, values, scale in zip(observed.keys(), observed.values(), scales):
            parts.append((sol[index] - values) / scale)
        return np.concatenate(parts)
    return residual


def _run_methods(model_name, residual, simulate, x0, bounds, names, settings, to_dict):
    """Run every estimation algorithm and keep the best one by RMSE."""
    fits = {}
    for method in ParameterEstimator.METHODS:
        estimator = ParameterEstimator(method, settings["max_iterations"], settings["tolerance"])
        try:
            fits[method] = estimator.fit(residual, x0, bounds, names)
        except Exception as exc:  # a failing algorithm must not stop the others
            LOGGER.warning("%s estimation with %s failed: %s", model_name, method, exc)
    if not fits:
        raise RuntimeError(f"all estimation methods failed for {model_name}")
    best_method = min(fits, key=lambda m: fits[m]["rmse"])
    best = fits[best_method]
    sol = simulate(best["x"])
    predicted = to_dict(sol) if sol is not None else {}
    LOGGER.info("%s best method %s, RMSE %.6g", model_name, best_method, best["rmse"])
    return {"model": model_name, "methods": fits, "best_method": best_method,
            "best": best, "predicted": predicted}


def estimate_sir(population, observed_i, observed_r, settings):
    """Estimate beta and gamma of the SIR model from active infected and removed counts.

    The initial infected count is at least 1 so that the epidemic is not
    trivially zero. Residuals are normalised by the largest observed value.
    """
    observed_i = np.asarray(observed_i, dtype=float)
    observed_r = np.asarray(observed_r, dtype=float)
    n = observed_i.size
    if n < 3:
        raise ValueError("at least 3 observations are required for estimation")
    i0 = max(float(observed_i[0]), 1.0)
    r0 = float(observed_r[0])
    simulate = _sir_simulator(population, i0, r0, n)
    scales = [max(float(np.max(np.abs(observed_i))), 1.0),
              max(float(np.max(np.abs(observed_r))), 1.0)]
    residual = _residual_factory(
        lambda p: simulate(p), {1: observed_i, 2: observed_r}, scales, n)
    x0 = np.array([0.3, 0.05])
    bounds = (np.array([1e-6, 1e-6]), np.array([5.0, 5.0]))
    result = _run_methods(
        "SIR", residual, simulate, x0, bounds, ("beta", "gamma"), settings,
        lambda sol: {"S": sol[0], "I": sol[1], "R": sol[2]})
    result["r0_basic"] = result["best"]["x"][0] / result["best"]["x"][1]
    return result


def estimate_seir(population, observed_e, observed_i, observed_r, settings):
    """Estimate beta_eff (= beta * contact rate), sigma and gamma of the SEIR model.

    Only the infected and removed series are fitted; the exposed series is a
    proxy and is used only to initialise the model.
    """
    observed_e = np.asarray(observed_e, dtype=float)
    observed_i = np.asarray(observed_i, dtype=float)
    observed_r = np.asarray(observed_r, dtype=float)
    n = observed_i.size
    if n < 3:
        raise ValueError("at least 3 observations are required for estimation")
    e0 = max(float(observed_e[0]), 0.0)
    i0 = max(float(observed_i[0]), 1.0)
    r0 = float(observed_r[0])
    simulate = _seir_simulator(population, e0, i0, r0, n)
    scales = [max(float(np.max(np.abs(observed_i))), 1.0),
              max(float(np.max(np.abs(observed_r))), 1.0)]
    residual = _residual_factory(
        lambda p: simulate(p), {2: observed_i, 3: observed_r}, scales, n)
    x0 = np.array([0.5, 0.2, 0.05])
    bounds = (np.array([1e-6, 1e-3, 1e-6]), np.array([5.0, 5.0, 5.0]))
    result = _run_methods(
        "SEIR", residual, simulate, x0, bounds, ("beta_eff", "sigma", "gamma"), settings,
        lambda sol: {"S": sol[0], "E": sol[1], "I": sol[2], "R": sol[3]})
    x = result["best"]["x"]
    result["r0_basic"] = x[0] / x[2]
    return result


def write_estimation_report(path, fits):
    """Write output/results/parameter_estimation.txt for the given fit dictionaries."""
    lines = ["Parameter estimation results (processed Hubei COVID-19 data)", ""]
    for fit in fits:
        if fit is None:
            lines.append("Estimation skipped (data unavailable).")
            lines.append("")
            continue
        best = fit["best"]
        lines.append(f"Model: {fit['model']}")
        lines.append(f"  Best method: {fit['best_method']} (RMSE of normalised residuals = {best['rmse']:.6g})")
        for param in best["parameters"]:
            lines.append(f"  {param.parameter_name} = {param.fitted_value:.6g} "
                         f"+/- {param.error:.3g} (standard error)")
        lines.append(f"  Basic reproduction number R0 = {fit['r0_basic']:.4f}")
        lines.append("  Method comparison:")
        for method, res in fit["methods"].items():
            lines.append(f"    {method}: RMSE={res['rmse']:.6g}, success={res['success']}, "
                         f"message={res['message']}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
