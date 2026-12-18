"""Parameter estimation for SI, SIR and SEIR models against observed daily series."""

import numpy as np
from scipy.optimize import least_squares

from data_processing import write_text_file
from models.integrators import steps_per_day
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel

BIG_RESIDUAL = 1e6


def simulate_fitted(model, params, population, initial, days, dt=1.0):
    """Simulate the named model ("SI", "SIR" or "SEIR") with the given parameters.

    ``initial`` supplies I0, R0 and (for SEIR) E0. Returns the model's result dict.
    """
    i0 = float(initial["I0"])
    r0 = float(initial.get("R0", 0.0))
    e0 = float(initial.get("E0", 0.0))
    if model == "SI":
        cfg = {"N": population, "beta": params["beta"], "r": 1.0,
               "S0": population - i0, "I0": i0, "days": days, "dt": dt}
        return SIModel(cfg).run_simulation()
    if model == "SIR":
        cfg = {"N": population, "beta": params["beta"], "gamma": params["gamma"],
               "I0": i0, "R0": r0, "days": days, "dt": dt}
        return SIRModel(cfg).run_simulation()
    if model == "SEIR":
        cfg = {"N": population, "beta": params["beta"], "sigma": params["sigma"],
               "gamma": params["gamma"], "E0": e0, "I0": i0, "R0": r0,
               "days": days, "dt": dt}
        return SEIRModel(cfg).run_simulation()
    raise ValueError(f"unknown model {model!r}")


def _as_series(name, values):
    """Validate an observed series: 1-D, finite, at least three points."""
    arr = np.asarray(values, dtype=float)
    if arr.ndim != 1 or arr.size < 3:
        raise ValueError(f"{name} must be a 1-D series with at least 3 points")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    return arr


def _error_metrics(observed, predicted):
    """Return (MSE, MAE) between two arrays."""
    diff = np.asarray(predicted, dtype=float) - np.asarray(observed, dtype=float)
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


class ParameterEstimator:
    """Least-squares fitting of SI, SIR and SEIR parameters to observed series."""

    def __init__(self, population, dt=1.0):
        self.population = float(population)
        if not np.isfinite(self.population) or self.population <= 0:
            raise ValueError("population must be a positive number")
        steps_per_day(dt)
        self.dt = float(dt)

    def fit_si(self, I_obs):
        """Fit the effective SI rate beta (r = 1) to observed infectious counts."""
        i_obs = _as_series("I_obs", I_obs)
        initial = {"I0": max(float(i_obs[0]), 1.0)}
        pairs = [("I", i_obs, _scale(i_obs))]
        return self._fit("SI", ["beta"], [0.1], [1e-8], [10.0],
                         pairs, initial, len(i_obs) - 1)

    def fit_sir(self, I_obs, R_obs):
        """Fit beta and gamma of the SIR model to observed I and R series."""
        i_obs = _as_series("I_obs", I_obs)
        r_obs = _as_series("R_obs", R_obs)
        _check_same_length(i_obs, r_obs)
        initial = {"I0": max(float(i_obs[0]), 1.0), "R0": max(float(r_obs[0]), 0.0)}
        pairs = [("I", i_obs, _scale(i_obs)), ("R", r_obs, _scale(r_obs))]
        return self._fit("SIR", ["beta", "gamma"], [0.2, 0.1],
                         [1e-6, 1e-6], [5.0, 5.0], pairs, initial, len(i_obs) - 1)

    def fit_seir(self, E_obs, I_obs, R_obs):
        """Fit beta, sigma and gamma of the SEIR model to observed E, I and R series."""
        e_obs = _as_series("E_obs", E_obs)
        i_obs = _as_series("I_obs", I_obs)
        r_obs = _as_series("R_obs", R_obs)
        _check_same_length(e_obs, i_obs, r_obs)
        initial = {"E0": max(float(e_obs[0]), 0.0),
                   "I0": max(float(i_obs[0]), 1.0),
                   "R0": max(float(r_obs[0]), 0.0)}
        pairs = [("E", e_obs, _scale(e_obs)), ("I", i_obs, _scale(i_obs)),
                 ("R", r_obs, _scale(r_obs))]
        return self._fit("SEIR", ["beta", "sigma", "gamma"], [0.2, 0.2, 0.1],
                         [1e-6, 1e-4, 1e-6], [5.0, 5.0, 5.0],
                         pairs, initial, len(e_obs) - 1)

    def _fit(self, model, names, x0, lower, upper, pairs, initial, days):
        """Run bounded least squares and compute standard errors and metrics."""
        total = sum(len(obs) - 1 for _, obs, _ in pairs)

        def residual(theta):
            params = dict(zip(names, theta))
            try:
                sim = simulate_fitted(model, params, self.population, initial,
                                      days, self.dt)
            except ValueError:
                return np.full(total, BIG_RESIDUAL)
            return np.concatenate([(sim[key][1:] - obs[1:]) / scale
                                   for key, obs, scale in pairs])

        try:
            res = least_squares(residual, np.asarray(x0, dtype=float),
                                bounds=(np.asarray(lower, float), np.asarray(upper, float)),
                                method="trf", max_nfev=500)
        except Exception as exc:
            raise RuntimeError(f"{model} parameter fitting failed: {exc}") from exc

        params = {name: float(value) for name, value in zip(names, res.x)}
        std_errors = _standard_errors(res, len(names))
        fitted = simulate_fitted(model, params, self.population, initial, days, self.dt)
        i_key, i_obs = next((k, o) for k, o, _ in pairs if k == "I")
        mse, mae = _error_metrics(i_obs, fitted["I"])
        return {
            "model": model,
            "params": params,
            "std_errors": std_errors,
            "initial": dict(initial),
            "mse": mse,
            "mae": mae,
            "success": bool(res.success),
            "message": str(res.message),
            "predicted": {k: fitted[k] for k in ("S", "E", "I", "R") if k in fitted},
        }


def _scale(arr):
    """Normalisation scale for residuals (at least 1)."""
    return max(float(np.max(np.abs(arr))), 1.0)


def _check_same_length(*arrays):
    """Ensure all observed series have the same length."""
    lengths = {len(a) for a in arrays}
    if len(lengths) != 1:
        raise ValueError("observed series must have equal lengths")


def _standard_errors(res, n_params):
    """Approximate standard errors from the Jacobian at the solution."""
    n_res = res.fun.size
    dof = max(n_res - n_params, 1)
    s2 = 2.0 * res.cost / dof
    try:
        cov = np.linalg.pinv(res.jac.T @ res.jac) * s2
        se = np.sqrt(np.maximum(np.diag(cov), 0.0))
    except np.linalg.LinAlgError:
        se = np.full(n_params, np.nan)
    return se


def write_estimation_report(path, fits, population, n_obs):
    """Write fitted parameters, standard errors and fit errors to a text file."""
    lines = [
        "Parameter estimation results",
        "=" * 60,
        f"Population N = {population:g}",
        f"Number of observation days = {n_obs}",
        "",
    ]
    for name in ("SI", "SIR", "SEIR"):
        fit = fits.get(name)
        if fit is None:
            lines.append(f"[{name}] not fitted")
            lines.append("")
            continue
        lines.append(f"[{name}] converged={fit['success']} ({fit['message']})")
        for param, value in fit["params"].items():
            se = fit["std_errors"][param]
            lines.append(f"  {param} = {value:.6f} +/- {se:.6f} (standard error)")
        lines.append(f"  Error on I series: MSE = {fit['mse']:.4f}, MAE = {fit['mae']:.4f}")
        lines.append("")
    return write_text_file(path, "\n".join(lines) + "\n")
