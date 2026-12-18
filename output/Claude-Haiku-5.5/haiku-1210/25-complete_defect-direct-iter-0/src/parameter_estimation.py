"""Parameter estimation for SI, SIR and SEIR models fitted to observed data.

Observed series (daily values): I (infectious) and R (removed) are fitted in
least squares with residuals scaled by the series maximum; E is used only to
set the initial exposed count.
"""

import logging
import os

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

LOGGER = logging.getLogger(__name__)

# Index of observed compartments in the state vector of each model.
_LAYOUT = {"SI": {"I": 1}, "SIR": {"I": 1, "R": 2}, "SEIR": {"I": 2, "R": 3}}
_PARAM_NAMES = {"SI": ("beta_eff",), "SIR": ("beta", "gamma"),
                "SEIR": ("beta", "sigma", "gamma")}
_START = {"SI": [0.3], "SIR": [0.3, 0.1], "SEIR": [0.3, 0.2, 0.1]}
_LOWER = 1e-6
_UPPER = 10.0


def _si_rhs(t, y, beta, population):
    s, i = y
    new = beta * s * i / population
    return [-new, new]


def _sir_rhs(t, y, beta, gamma, population):
    s, i, _ = y
    new = beta * s * i / population
    return [-new, new - gamma * i, gamma * i]


def _seir_rhs(t, y, beta, sigma, gamma, population):
    s, e, i, _ = y
    new = beta * s * i / population
    return [-new, new - sigma * e, sigma * e - gamma * i, gamma * i]


_RHS = {"SI": _si_rhs, "SIR": _sir_rhs, "SEIR": _seir_rhs}


def _clean(values, name):
    arr = np.asarray(values, dtype=float)
    if arr.ndim != 1:
        raise ValueError(f"observed '{name}' must be one-dimensional")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"observed '{name}' contains non-finite values")
    return arr


class ParameterEstimator:
    """Least-squares fitting of SI, SIR and SEIR models to daily data."""

    def __init__(self, population, observed):
        population = float(population)
        if not np.isfinite(population) or population <= 0:
            raise ValueError("population must be a positive number")
        if not isinstance(observed, dict) or "I" not in observed or "R" not in observed:
            raise ValueError("observed must be a dict containing 'I' and 'R' arrays")
        self.N = population
        self.obs_I = _clean(observed["I"], "I")
        self.obs_R = _clean(observed["R"], "R")
        if observed.get("E") is not None:
            self.obs_E = _clean(observed["E"], "E")
        else:
            self.obs_E = np.zeros_like(self.obs_I)
        if not (self.obs_I.size == self.obs_R.size == self.obs_E.size):
            raise ValueError("observed series must have the same length")
        if self.obs_I.size < 5:
            raise ValueError("at least 5 observations are required")
        self.t = np.arange(self.obs_I.size, dtype=float)
        self.scale_I = max(float(np.max(self.obs_I)), 1.0)
        self.scale_R = max(float(np.max(self.obs_R)), 1.0)

    def _initial_state(self, model):
        i0 = float(self.obs_I[0])
        r0 = float(self.obs_R[0])
        e0 = float(self.obs_E[0])
        if model == "SI":
            return [self.N - i0, i0]
        if model == "SIR":
            return [self.N - i0 - r0, i0, r0]
        return [self.N - e0 - i0 - r0, e0, i0, r0]

    def _simulate(self, model, params):
        """Integrate the model at the observation times; None on failure."""
        y0 = self._initial_state(model)
        args = tuple(float(p) for p in params) + (self.N,)
        try:
            sol = solve_ivp(_RHS[model], (self.t[0], self.t[-1]), y0,
                            t_eval=self.t, args=args, method="LSODA",
                            rtol=1e-6, atol=1e-3)
        except Exception as exc:  # solver failure is handled by a penalty residual
            LOGGER.debug("ODE integration failed: %s", exc)
            return None
        if not sol.success or sol.y.shape[1] != self.t.size:
            return None
        return sol.y

    def _residuals(self, params, model):
        """Stacked, scaled residuals of the observed compartments."""
        layout = _LAYOUT[model]
        expected = len(layout) * self.t.size
        sim = self._simulate(model, params)
        if sim is None:
            return np.full(expected, 1e3)
        pieces = []
        if "I" in layout:
            pieces.append((sim[layout["I"]] - self.obs_I) / self.scale_I)
        if "R" in layout:
            pieces.append((sim[layout["R"]] - self.obs_R) / self.scale_R)
        residuals = np.concatenate(pieces)
        return np.nan_to_num(residuals, nan=1e3, posinf=1e3, neginf=-1e3)

    def _fit(self, model):
        """Fit one model and return a dictionary with estimates and errors."""
        names = _PARAM_NAMES[model]
        x0 = np.array(_START[model], dtype=float)
        lower = np.full(x0.size, _LOWER)
        upper = np.full(x0.size, _UPPER)
        result = least_squares(self._residuals, x0, args=(model,),
                               bounds=(lower, upper), method="trf",
                               x_scale="jac", max_nfev=2000)
        params = result.x
        resid = result.fun
        dof = max(resid.size - params.size, 1)
        sigma2 = float(np.sum(resid ** 2)) / dof
        try:
            cov = np.linalg.pinv(result.jac.T @ result.jac) * sigma2
            std_err = np.sqrt(np.clip(np.diag(cov), 0.0, None))
        except np.linalg.LinAlgError:
            std_err = np.full(params.size, np.nan)

        sim = self._simulate(model, params)
        layout = _LAYOUT[model]
        rmse_i = float("nan")
        rmse_r = float("nan")
        if sim is not None:
            rmse_i = float(np.sqrt(np.mean((sim[layout["I"]] - self.obs_I) ** 2)))
            if "R" in layout:
                rmse_r = float(np.sqrt(np.mean((sim[layout["R"]] - self.obs_R) ** 2)))

        parameters = {name: float(v) for name, v in zip(names, params)}
        errors = {name: float(v) for name, v in zip(names, std_err)}
        rel = {name: (100.0 * errors[name] / abs(parameters[name])
                      if parameters[name] != 0 else float("nan"))
               for name in names}
        entry = {
            "model": model,
            "parameters": parameters,
            "standard_errors": errors,
            "relative_errors_percent": rel,
            "rmse_I": rmse_i,
            "rmse_R": rmse_r,
            "cost": float(result.cost),
            "success": bool(result.success),
            "n_points": int(self.t.size),
        }
        if model in ("SIR", "SEIR"):
            entry["R0"] = parameters["beta"] / parameters["gamma"]
        return entry

    def fit_si(self):
        """Fit the SI model (beta_eff = beta * r) to the infectious series."""
        return self._fit("SI")

    def fit_sir(self):
        """Fit beta and gamma of the SIR model."""
        return self._fit("SIR")

    def fit_seir(self):
        """Fit beta, sigma and gamma of the SEIR model."""
        return self._fit("SEIR")

    def fit_all(self):
        """Fit all three models and return a dict keyed by model name."""
        return {"SI": self.fit_si(), "SIR": self.fit_sir(), "SEIR": self.fit_seir()}


def _fmt(value, spec=".6g"):
    return format(value, spec)


def write_parameter_estimates(path, estimates, population):
    """Write fitted parameters, standard errors and fit statistics to a text file."""
    any_entry = next(iter(estimates.values()))
    lines = [
        "Parameter estimation results",
        f"Population N = {population:.0f}",
        f"Observations = {any_entry['n_points']}",
        "",
    ]
    for model in ("SI", "SIR", "SEIR"):
        if model not in estimates:
            continue
        entry = estimates[model]
        lines.append(f"Model: {model}")
        for name, value in entry["parameters"].items():
            se = entry["standard_errors"][name]
            rel = entry["relative_errors_percent"][name]
            lines.append(f"  {name} = {_fmt(value)} +/- {_fmt(se, '.3g')} "
                         f"(relative error {_fmt(rel, '.2f')}%)")
        if "R0" in entry:
            lines.append(f"  R0 (beta/gamma) = {_fmt(entry['R0'], '.4f')}")
        lines.append(f"  RMSE(I) = {_fmt(entry['rmse_I'], '.4f')}")
        if not np.isnan(entry["rmse_R"]):
            lines.append(f"  RMSE(R) = {_fmt(entry['rmse_R'], '.4f')}")
        lines.append(f"  least-squares cost = {_fmt(entry['cost'], '.4g')}")
        lines.append(f"  converged = {entry['success']}")
        lines.append("")
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
