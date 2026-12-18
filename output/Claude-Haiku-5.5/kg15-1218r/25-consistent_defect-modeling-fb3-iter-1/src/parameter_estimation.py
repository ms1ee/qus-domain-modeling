"""Parameter estimation for SIR and SEIR models fitted to processed real data."""

import logging
from dataclasses import dataclass

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

logger = logging.getLogger(__name__)

PENALTY = 1e6


@dataclass
class EstimationResult:
    """One fitted parameter with its standard error."""
    parameterName: str
    fittedValue: float
    error: float


# ---------------------------------------------------------------------------
# Forward models used by the fit
# ---------------------------------------------------------------------------
def _simulate(rhs, y0, n_days):
    """Integrate with LSODA and return the trajectory sampled at daily points."""
    if n_days < 2:
        return None
    sol = solve_ivp(rhs, (0.0, float(n_days - 1)), y0,
                    t_eval=np.arange(n_days, dtype=float),
                    method="LSODA", rtol=1e-6, atol=1e-3)
    if not sol.success or sol.y.shape[1] != n_days:
        return None
    return sol.y


def predict_sir(beta, gamma, population, initial_i, initial_r, n_days):
    """Daily S, I, R predicted by the SIR model; None when integration fails."""
    s0 = population - initial_i - initial_r

    def rhs(_t, y):
        s, i, _r = y
        infection = beta * s * i / population
        return [-infection, infection - gamma * i, gamma * i]

    y = _simulate(rhs, [s0, initial_i, initial_r], n_days)
    if y is None:
        return None
    return {"S": y[0], "I": y[1], "R": y[2]}


def predict_seir(beta, sigma, gamma, population, initial_e, initial_i, initial_r, n_days):
    """Daily S, E, I, R predicted by the SEIR model; None when integration fails."""
    s0 = population - initial_e - initial_i - initial_r

    def rhs(_t, y):
        s, e, i, _r = y
        infection = beta * s * i / population
        return [-infection, infection - sigma * e, sigma * e - gamma * i, gamma * i]

    y = _simulate(rhs, [s0, initial_e, initial_i, initial_r], n_days)
    if y is None:
        return None
    return {"S": y[0], "E": y[1], "I": y[2], "R": y[3]}


def _column(series, name):
    if name not in series:
        raise ValueError(f"series has no column '{name}'")
    return np.asarray(series[name], dtype=float)


def _check_arrays(*arrays):
    n = len(arrays[0])
    if any(len(a) != n for a in arrays):
        raise ValueError("observed series have different lengths")
    if n < 3:
        raise ValueError("at least three observations are required for fitting")
    return n


class ParameterEstimator:
    """Least-squares fitting of SIR and SEIR parameters to observed series."""

    SUPPORTED_METHODS = ("trf", "dogbox")

    def __init__(self, method="trf", convergenceTolerance=1e-8):
        if method not in self.SUPPORTED_METHODS:
            raise ValueError(f"unsupported method '{method}'; choose from {self.SUPPORTED_METHODS}")
        if not convergenceTolerance > 0:
            raise ValueError("convergenceTolerance must be positive")
        self.method = method
        self.convergenceTolerance = float(convergenceTolerance)

    def _optimize(self, residual_fn, p0, lower, upper):
        """Run least_squares; return (parameters, standard errors, rmse, success)."""
        tol = self.convergenceTolerance
        res = least_squares(residual_fn, p0, bounds=(lower, upper), method=self.method,
                            ftol=tol, xtol=tol, gtol=tol, x_scale="jac", max_nfev=500)
        n_obs = res.fun.size
        n_par = res.x.size
        dof = max(n_obs - n_par, 1)
        s2 = 2.0 * res.cost / dof
        try:
            cov = np.linalg.pinv(res.jac.T @ res.jac) * s2
            std_err = np.sqrt(np.clip(np.diag(cov), 0.0, None))
        except np.linalg.LinAlgError:
            logger.warning("Covariance could not be computed; standard errors set to NaN")
            std_err = np.full(n_par, np.nan)
        rmse = float(np.sqrt(np.mean(res.fun ** 2)))
        if not res.success:
            logger.warning("Optimizer reported: %s", res.message)
        return res.x, std_err, rmse, bool(res.success)

    @staticmethod
    def _or_nan(prediction, key, n_days):
        if prediction is None or key not in prediction:
            return np.full(n_days, np.nan)
        return np.asarray(prediction[key], dtype=float)

    def fit_sir(self, series, population):
        """Fit beta and gamma of the SIR model to active infections I and removed R.

        Returns a dict with keys: model, N, params, results (EstimationResult list),
        rmse, success, prediction (dict of daily arrays or None).
        """
        observed_i = _column(series, "I")
        observed_r = _column(series, "R")
        n = _check_arrays(observed_i, observed_r)
        i_init, r_init = float(observed_i[0]), float(observed_r[0])

        def residuals(p):
            pred = predict_sir(p[0], p[1], population, i_init, r_init, n)
            if pred is None:
                return np.full(2 * n, PENALTY)
            return np.concatenate([pred["I"] - observed_i, pred["R"] - observed_r])

        x, std_err, rmse, success = self._optimize(residuals, [0.3, 0.1],
                                                   [1e-6, 1e-6], [5.0, 5.0])
        beta, gamma = float(x[0]), float(x[1])
        se_beta, se_gamma = float(std_err[0]), float(std_err[1])
        if gamma > 0:
            r0 = beta / gamma
            se_r0 = math_sqrt((se_beta / gamma) ** 2 + (beta * se_gamma / gamma ** 2) ** 2)
        else:
            r0, se_r0 = float("inf"), float("nan")
        results = [
            EstimationResult("beta", beta, se_beta),
            EstimationResult("gamma", gamma, se_gamma),
            EstimationResult("R0", r0, se_r0),
        ]
        prediction = predict_sir(beta, gamma, population, i_init, r_init, n)
        return {"model": "SIR", "N": population, "params": {"beta": beta, "gamma": gamma},
                "results": results, "rmse": rmse, "success": success, "prediction": prediction}

    def fit_seir(self, series, population):
        """Fit beta, sigma and gamma of the SEIR model to E, I and R.

        Returns a dict with the same structure as fit_sir().
        """
        observed_e = _column(series, "E")
        observed_i = _column(series, "I")
        observed_r = _column(series, "R")
        n = _check_arrays(observed_e, observed_i, observed_r)
        e_init, i_init, r_init = float(observed_e[0]), float(observed_i[0]), float(observed_r[0])

        def residuals(p):
            pred = predict_seir(p[0], p[1], p[2], population, e_init, i_init, r_init, n)
            if pred is None:
                return np.full(3 * n, PENALTY)
            return np.concatenate([pred["E"] - observed_e,
                                   pred["I"] - observed_i,
                                   pred["R"] - observed_r])

        x, std_err, rmse, success = self._optimize(residuals, [0.3, 0.2, 0.1],
                                                   [1e-6, 1e-6, 1e-6], [5.0, 5.0, 5.0])
        beta, sigma, gamma = float(x[0]), float(x[1]), float(x[2])
        results = [
            EstimationResult("beta", beta, float(std_err[0])),
            EstimationResult("sigma", sigma, float(std_err[1])),
            EstimationResult("gamma", gamma, float(std_err[2])),
        ]
        if gamma > 0:
            results.append(EstimationResult("R0", beta / gamma, float("nan")))
        prediction = predict_seir(beta, sigma, gamma, population, e_init, i_init, r_init, n)
        return {"model": "SEIR", "N": population,
                "params": {"beta": beta, "sigma": sigma, "gamma": gamma},
                "results": results, "rmse": rmse, "success": success, "prediction": prediction}


def math_sqrt(value):
    """Square root that returns NaN for negative round-off values."""
    return float(np.sqrt(value)) if value >= 0 else float("nan")


def write_estimation_report(fits, path, method, tolerance):
    """Write fitted values, standard errors and fit quality to a text file."""
    import os
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    lines = [
        "Parameter estimation results (Hubei COVID-19 data)",
        f"method: {method}",
        f"convergence tolerance: {tolerance:g}",
        "error = standard error from the least-squares Jacobian",
        "",
    ]
    for fit in fits:
        lines.append(f"{fit['model']} model (N = {fit['N']})")
        for result in fit["results"]:
            lines.append(f"  {result.parameterName:<8s} fitted = {result.fittedValue:.6g}"
                         f"   error = {result.error:.6g}")
        lines.append(f"  RMSE (fitted vs observed) = {fit['rmse']:.6g}")
        lines.append(f"  optimizer converged = {fit['success']}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path
