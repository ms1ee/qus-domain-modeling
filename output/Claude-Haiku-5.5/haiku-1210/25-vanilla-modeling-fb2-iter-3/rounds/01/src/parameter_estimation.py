"""Parameter estimation for SIR and SEIR models fitted to daily epidemic data."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares, minimize

logger = logging.getLogger(__name__)

PENALTY = 1e6
OBSERVATION_INDEX = {"SIR": (1, 2), "SEIR": (2, 3)}  # column indices of I and R

MODEL_SPECS = {
    "SIR": {"names": ("beta", "gamma"), "lower": (1e-6, 1e-6), "upper": (5.0, 5.0),
            "initial_guess": (0.3, 0.1)},
    "SEIR": {"names": ("beta", "sigma", "gamma"), "lower": (1e-6, 1e-6, 1e-6),
             "upper": (5.0, 5.0, 5.0), "initial_guess": (0.3, 0.2, 0.1)},
}


@dataclass
class EstimationResult:
    """Fitted parameters and goodness-of-fit information."""

    model_name: str
    fitted_beta: float
    fitted_gamma: float
    fitted_sigma: float | None
    error: float
    relative_error: float
    algorithm: str
    candidate_costs: dict = field(default_factory=dict)


def simulate_model(model_name: str, params, initial_state, t_eval, population: float):
    """Solve the SIR or SEIR ODE on the given time grid. Returns array (n, k) or None."""
    t_eval = np.asarray(t_eval, dtype=float)
    if model_name == "SIR":
        beta, gamma = params

        def rhs(_t, y):
            s, i, _r = y
            infection = beta * s * i / population
            return [-infection, infection - gamma * i, gamma * i]
    elif model_name == "SEIR":
        beta, sigma, gamma = params

        def rhs(_t, y):
            s, e, i, _r = y
            infection = beta * s * i / population
            return [-infection, infection - sigma * e, sigma * e - gamma * i, gamma * i]
    else:
        raise ValueError(f"unknown model '{model_name}'")
    solution = solve_ivp(rhs, (t_eval[0], t_eval[-1]), initial_state, t_eval=t_eval,
                         method="LSODA", rtol=1e-6, atol=1e-3)
    if not solution.success or solution.y.shape[1] != t_eval.size:
        return None
    return solution.y.T


def _initial_state(model_name: str, population: float, i0: float, r0: float, e0: float) -> list[float]:
    s0 = max(population - i0 - r0 - e0, 0.0)
    if model_name == "SEIR":
        return [s0, e0, i0, r0]
    return [s0, i0, r0]


class ParameterEstimator:
    """Fits transmission parameters by least squares on the infectious and removed series."""

    def __init__(self, population: float) -> None:
        if population <= 0:
            raise ValueError("population must be positive")
        self.population = float(population)

    def _residuals(self, params, model_name, initial, t, obs_i, obs_r, scale_i, scale_r):
        sim = simulate_model(model_name, params, initial, t, self.population)
        if sim is None:
            return np.full(2 * t.size, PENALTY)
        i_idx, r_idx = OBSERVATION_INDEX[model_name]
        return np.concatenate(((sim[:, i_idx] - obs_i) / scale_i,
                               (sim[:, r_idx] - obs_r) / scale_r))

    def fit(self, model_name: str, infected, removed, exposed=None) -> EstimationResult:
        """Fit SIR (beta, gamma) or SEIR (beta, sigma, gamma).

        Two algorithms are run (trust-region least squares and Nelder-Mead); the
        result with the lower sum of squares is returned.
        """
        if model_name not in MODEL_SPECS:
            raise ValueError(f"unsupported model '{model_name}'")
        spec = MODEL_SPECS[model_name]
        obs_i = np.asarray(infected, dtype=float)
        obs_r = np.asarray(removed, dtype=float)
        if obs_i.size != obs_r.size or obs_i.size < 3:
            raise ValueError("at least 3 aligned observations are required for fitting")
        if not (np.all(np.isfinite(obs_i)) and np.all(np.isfinite(obs_r))):
            raise ValueError("observed series contain non-finite values")
        e0 = 0.0
        if model_name == "SEIR":
            if exposed is None:
                raise ValueError("SEIR fitting requires the exposed series")
            e0 = float(np.asarray(exposed, dtype=float)[0])
        t = np.arange(obs_i.size, dtype=float)
        scale_i = max(float(np.max(np.abs(obs_i))), 1.0)
        scale_r = max(float(np.max(np.abs(obs_r))), 1.0)
        initial = _initial_state(model_name, self.population, obs_i[0], obs_r[0], e0)
        lower = np.array(spec["lower"], dtype=float)
        upper = np.array(spec["upper"], dtype=float)
        x0 = np.array(spec["initial_guess"], dtype=float)

        def residuals(p):
            return self._residuals(p, model_name, initial, t, obs_i, obs_r, scale_i, scale_r)

        candidates: dict[str, tuple[np.ndarray, float]] = {}
        ls_result = least_squares(residuals, x0, bounds=(lower, upper), method="trf")
        candidates["least_squares (trf)"] = (ls_result.x, float(np.sum(ls_result.fun ** 2)))
        nm_result = minimize(lambda p: float(np.sum(residuals(p) ** 2)), x0,
                             method="Nelder-Mead", bounds=list(zip(lower, upper)),
                             options={"maxiter": 4000, "xatol": 1e-9, "fatol": 1e-14})
        candidates["Nelder-Mead"] = (np.clip(nm_result.x, lower, upper), float(nm_result.fun))

        algorithm, (best, _) = min(candidates.items(), key=lambda item: item[1][1])
        best = np.clip(best, lower, upper)
        values = dict(zip(spec["names"], [float(v) for v in best]))
        sim = simulate_model(model_name, [values[n] for n in spec["names"]], initial, t,
                             self.population)
        if sim is None:
            raise RuntimeError(f"fitted {model_name} parameters could not be simulated")
        i_idx, r_idx = OBSERVATION_INDEX[model_name]
        residual_all = np.concatenate((sim[:, i_idx] - obs_i, sim[:, r_idx] - obs_r))
        rmse = float(np.sqrt(np.mean(residual_all ** 2)))
        logger.info("%s fit: %s, RMSE=%.2f", model_name, values, rmse)
        return EstimationResult(
            model_name=model_name,
            fitted_beta=values["beta"],
            fitted_gamma=values["gamma"],
            fitted_sigma=values.get("sigma"),
            error=rmse,
            relative_error=rmse / self.population,
            algorithm=algorithm,
            candidate_costs={name: cost for name, (_, cost) in candidates.items()},
        )

    def predict(self, result: EstimationResult, infected, removed, exposed=None):
        """Simulate a fitted model from the observed day-0 state. Returns (I_pred, R_pred)."""
        names = MODEL_SPECS[result.model_name]["names"]
        known = {"beta": result.fitted_beta, "gamma": result.fitted_gamma,
                 "sigma": result.fitted_sigma}
        params = [known[name] for name in names]
        obs_i = np.asarray(infected, dtype=float)
        obs_r = np.asarray(removed, dtype=float)
        e0 = float(np.asarray(exposed, dtype=float)[0]) if exposed is not None else 0.0
        initial = _initial_state(result.model_name, self.population, obs_i[0], obs_r[0], e0)
        t = np.arange(obs_i.size, dtype=float)
        sim = simulate_model(result.model_name, params, initial, t, self.population)
        if sim is None:
            raise RuntimeError(f"prediction for {result.model_name} failed")
        i_idx, r_idx = OBSERVATION_INDEX[result.model_name]
        return sim[:, i_idx], sim[:, r_idx]


def write_estimation_report(results: list[EstimationResult], path, population: float) -> str:
    """Write parameter estimates, errors and R0 estimates to a text file."""
    lines = ["Parameter estimation results",
             f"Population N = {population:,.0f}",
             "Error = RMSE of infectious and removed counts (persons); "
             "relative error = RMSE / N", ""]
    for res in results:
        lines.append(f"Model: {res.model_name}")
        lines.append(f"  Algorithm: {res.algorithm}")
        lines.append(f"  beta = {res.fitted_beta:.6f}")
        if res.fitted_sigma is not None:
            lines.append(f"  sigma = {res.fitted_sigma:.6f}")
        lines.append(f"  gamma = {res.fitted_gamma:.6f}")
        if res.fitted_gamma > 0:
            lines.append(f"  R0 (beta/gamma) = {res.fitted_beta / res.fitted_gamma:.4f}")
        lines.append(f"  Error (RMSE, persons) = {res.error:.4f}")
        lines.append(f"  Relative error (RMSE/N) = {res.relative_error:.6e}")
        for name, cost in res.candidate_costs.items():
            lines.append(f"  Candidate {name}: sum of squares = {cost:.6e}")
        lines.append("")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return str(out)
