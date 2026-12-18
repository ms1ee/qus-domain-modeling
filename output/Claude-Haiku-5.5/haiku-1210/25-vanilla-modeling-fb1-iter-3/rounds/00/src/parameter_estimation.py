"""Parameter estimation for SI, SIR and SEIR models fitted to observed series.

Least-squares fitting (scipy.optimize.least_squares) of ODE solutions
(scipy.integrate.odeint) to the observed daily active infections (I) and
removed cases (R).  Standard errors come from the Jacobian at the optimum.
"""

import math
from dataclasses import dataclass

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares

PARAM_LOWER = 1e-6
PARAM_UPPER = 5.0


@dataclass
class ModelFit:
    """Result of fitting one model to the observed data."""

    model_name: str
    parameters: dict
    standard_errors: dict
    predictions: dict
    rmse: float
    success: bool
    message: str = ""


def _si_rhs(y, _t, beta_eff, population):
    s_val, i_val = y
    flow = beta_eff * s_val * i_val / population
    return [-flow, flow]


def _sir_rhs(y, _t, beta, gamma, population):
    s_val, i_val, _ = y
    infection = beta * s_val * i_val / population
    return [-infection, infection - gamma * i_val, gamma * i_val]


def _seir_rhs(y, _t, beta, sigma, gamma, population):
    s_val, e_val, i_val, _ = y
    infection = beta * s_val * i_val / population
    return [-infection, infection - sigma * e_val, sigma * e_val - gamma * i_val,
            gamma * i_val]


def _integrate(rhs, y0, t, args):
    """Integrate with odeint; return None when the solution is invalid."""
    try:
        sol = odeint(rhs, y0, t, args=args)
    except Exception:  # numerical failure for extreme parameters
        return None
    if not np.all(np.isfinite(sol)):
        return None
    return sol


def _fit(model_name, names, x0, simulate, observed):
    """Least-squares fit of the parameters ``names`` to the ``observed`` dict."""
    lower = np.full(len(names), PARAM_LOWER)
    upper = np.full(len(names), PARAM_UPPER)
    scales = {key: max(float(np.max(np.abs(values))), 1.0) for key, values in observed.items()}
    n_obs = sum(len(values) for values in observed.values())

    def residuals(params):
        pred = simulate(params)
        if pred is None:
            return np.full(n_obs, 1e3)
        parts = [np.nan_to_num((pred[key] - observed[key]) / scales[key],
                               nan=1e3, posinf=1e3, neginf=-1e3) for key in observed]
        return np.concatenate(parts)

    try:
        res = least_squares(residuals, np.asarray(x0, dtype=float),
                            bounds=(lower, upper), x_scale="jac", max_nfev=500)
    except Exception as exc:  # keep the pipeline alive if fitting fails
        nan_params = {name: math.nan for name in names}
        return ModelFit(model_name, nan_params, dict(nan_params), {}, math.nan, False, str(exc))

    params = {name: float(value) for name, value in zip(names, res.x)}
    dof = max(res.fun.size - len(names), 1)
    sigma2 = float(np.sum(res.fun ** 2)) / dof
    try:
        cov = np.linalg.inv(res.jac.T @ res.jac) * sigma2
        std_err = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:
        std_err = np.full(len(names), math.nan)
    standard_errors = {name: float(value) for name, value in zip(names, std_err)}

    predictions = simulate(res.x) or {}
    rmse = math.nan
    if "I" in predictions:
        rmse = float(np.sqrt(np.mean((predictions["I"] - observed["I"]) ** 2)))
    return ModelFit(model_name, params, standard_errors, predictions, rmse, bool(res.success))


def fit_si(i_obs, population):
    """Fit the SI model; the fitted parameter is beta_eff = beta * r."""
    i_obs = np.asarray(i_obs, dtype=float)
    t = np.arange(len(i_obs), dtype=float)
    i0 = max(float(i_obs[0]), 1.0)
    s0 = float(population) - i0

    def simulate(params):
        sol = _integrate(_si_rhs, [s0, i0], t, (params[0], float(population)))
        return None if sol is None else {"I": sol[:, 1]}

    return _fit("SI", ["beta_eff"], [0.3], simulate, {"I": i_obs})


def fit_sir(i_obs, r_obs, population):
    """Fit beta and gamma of the SIR model to active infections and removed cases."""
    i_obs = np.asarray(i_obs, dtype=float)
    r_obs = np.asarray(r_obs, dtype=float)
    t = np.arange(len(i_obs), dtype=float)
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    s0 = float(population) - i0 - r0

    def simulate(params):
        sol = _integrate(_sir_rhs, [s0, i0, r0], t,
                         (params[0], params[1], float(population)))
        return None if sol is None else {"I": sol[:, 1], "R": sol[:, 2]}

    return _fit("SIR", ["beta", "gamma"], [0.3, 0.1], simulate,
                {"I": i_obs, "R": r_obs})


def fit_seir(i_obs, r_obs, e_obs, population):
    """Fit beta, sigma and gamma of the SEIR model."""
    i_obs = np.asarray(i_obs, dtype=float)
    r_obs = np.asarray(r_obs, dtype=float)
    t = np.arange(len(i_obs), dtype=float)
    e0 = max(float(e_obs[0]), 0.0)
    i0 = max(float(i_obs[0]), 1.0)
    r0 = max(float(r_obs[0]), 0.0)
    s0 = float(population) - e0 - i0 - r0

    def simulate(params):
        sol = _integrate(_seir_rhs, [s0, e0, i0, r0], t,
                         (params[0], params[1], params[2], float(population)))
        return None if sol is None else {"I": sol[:, 2], "R": sol[:, 3]}

    return _fit("SEIR", ["beta", "sigma", "gamma"], [0.3, 0.2, 0.1], simulate,
                {"I": i_obs, "R": r_obs})


def fit_all(i_obs, r_obs, e_obs, population):
    """Fit SI, SIR and SEIR models; return a dict name -> ModelFit."""
    return {
        "SI": fit_si(i_obs, population),
        "SIR": fit_sir(i_obs, r_obs, population),
        "SEIR": fit_seir(i_obs, r_obs, e_obs, population),
    }


def write_parameter_estimation(fits, path, population, n_days):
    """Write fitted values, standard errors and RMSE to a text file."""
    lines = [
        "Parameter estimation results",
        "Data: Hubei Province COVID-19 daily series (active infections I, removed cases R)",
        f"Population N = {population}",
        f"Observations: {n_days} days",
        "Errors: standard_error from the Jacobian at the optimum; "
        "RMSE = root-mean-square error of fitted active infections",
        "",
    ]
    for name in ("SI", "SIR", "SEIR"):
        fit = fits.get(name)
        if fit is None:
            continue
        lines.append(f"Model: {name} (converged={fit.success})")
        for param, value in fit.parameters.items():
            se = fit.standard_errors.get(param, math.nan)
            lines.append(f"  {param}: fitted={value:.6g}, standard_error={se:.6g}")
        if name in ("SIR", "SEIR"):
            beta = fit.parameters.get("beta", math.nan)
            gamma = fit.parameters.get("gamma", math.nan)
            if gamma and math.isfinite(gamma):
                lines.append(f"  basic reproduction number beta/gamma = {beta / gamma:.6g}")
        lines.append(f"  RMSE(I) = {fit.rmse:.6g}")
        if fit.message:
            lines.append(f"  message: {fit.message}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(path)
