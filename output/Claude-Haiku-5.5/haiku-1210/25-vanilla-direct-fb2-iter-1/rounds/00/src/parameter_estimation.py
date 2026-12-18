"""Least-squares parameter estimation for SI, SIR and SEIR models."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Sequence, Tuple, Union

import numpy as np
from scipy.integrate import odeint
from scipy.optimize import least_squares


@dataclass
class FitResult:
    """Outcome of one parameter fit."""

    model: str
    parameters: Dict[str, float]
    std_errors: Dict[str, float]
    success: bool
    message: str
    cost: float
    predicted_cumulative: np.ndarray


def rmse_mae(observed, predicted) -> Tuple[float, float]:
    """Return root-mean-square error and mean absolute error."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    diff = pred - obs
    return float(np.sqrt(np.mean(diff ** 2))), float(np.mean(np.abs(diff)))


def _si_rhs(y, _t, rate: float, population: float):
    """SI right-hand side for a single state variable (infected)."""
    infected = y[0]
    return [rate * (population - infected) * infected / population]


def _sir_rhs(y, _t, beta: float, gamma: float, population: float):
    """SIR right-hand side."""
    susceptible, infected, _recovered = y
    infection = beta * susceptible * infected / population
    return [-infection, infection - gamma * infected, gamma * infected]


def _seir_rhs(y, _t, beta: float, sigma: float, gamma: float, population: float):
    """SEIR right-hand side."""
    susceptible, exposed, infected, _recovered = y
    infection = beta * susceptible * infected / population
    return [-infection, infection - sigma * exposed, sigma * exposed - gamma * infected,
            gamma * infected]


def simulate_si(rate: float, population: float, i0: float, n_points: int) -> np.ndarray:
    """Cumulative infected trajectory of the SI model at daily points."""
    times = np.arange(n_points, dtype=float)
    return odeint(_si_rhs, [i0], times, args=(rate, population))[:, 0]


def simulate_sir(beta, gamma, population, i0, r0, n_points) -> np.ndarray:
    """SIR trajectory (columns S, I, R) at daily points."""
    s0 = max(population - i0 - r0, 0.0)
    times = np.arange(n_points, dtype=float)
    return odeint(_sir_rhs, [s0, i0, r0], times, args=(beta, gamma, population))


def simulate_seir(beta, sigma, gamma, population, e0, i0, r0, n_points) -> np.ndarray:
    """SEIR trajectory (columns S, E, I, R) at daily points."""
    s0 = max(population - e0 - i0 - r0, 0.0)
    times = np.arange(n_points, dtype=float)
    return odeint(_seir_rhs, [s0, e0, i0, r0], times,
                  args=(beta, sigma, gamma, population))


def _standard_errors(fit) -> List[float]:
    """Approximate parameter standard errors from the Jacobian at the optimum."""
    n_params = fit.x.size
    dof = fit.fun.size - n_params
    if dof <= 0 or fit.jac is None:
        return [float("nan")] * n_params
    sigma2 = float(np.sum(fit.fun ** 2)) / dof
    try:
        covariance = np.linalg.pinv(fit.jac.T @ fit.jac) * sigma2
    except np.linalg.LinAlgError:
        return [float("nan")] * n_params
    return [float(np.sqrt(max(value, 0.0))) for value in np.diag(covariance)]


def _run_fit(
    model: str,
    names: Sequence[str],
    x0: Sequence[float],
    lower: Sequence[float],
    upper: Sequence[float],
    residual: Callable[[np.ndarray], np.ndarray],
    predict: Callable[[np.ndarray], np.ndarray],
) -> FitResult:
    """Run a bounded least-squares fit and package the outcome."""
    fit = least_squares(
        residual,
        np.asarray(x0, dtype=float),
        bounds=(np.asarray(lower, dtype=float), np.asarray(upper, dtype=float)),
        method="trf",
        max_nfev=2000,
    )
    errors = _standard_errors(fit)
    return FitResult(
        model=model,
        parameters={name: float(value) for name, value in zip(names, fit.x)},
        std_errors={name: value for name, value in zip(names, errors)},
        success=bool(fit.success),
        message=str(fit.message),
        cost=float(fit.cost),
        predicted_cumulative=np.asarray(predict(fit.x), dtype=float),
    )


def _clean(values) -> np.ndarray:
    """Convert observations to a float array with NaN replaced by 0."""
    array = np.asarray(values, dtype=float)
    return np.nan_to_num(array, nan=0.0)


def estimate_si(cumulative, population: float) -> FitResult:
    """Fit the SI transmission parameter k = beta*r to cumulative cases."""
    observed = _clean(cumulative)
    n_points = observed.size
    i0 = max(float(observed[0]), 1.0)

    def residual(p):
        return simulate_si(p[0], population, i0, n_points) - observed

    def predict(p):
        return simulate_si(p[0], population, i0, n_points)

    return _run_fit("SI", ["k"], [0.5], [1e-6], [10.0], residual, predict)


def estimate_sir(infected, recovered, population: float) -> FitResult:
    """Fit SIR parameters beta and gamma to active infections and removals."""
    obs_i = _clean(infected)
    obs_r = _clean(recovered)
    n_points = obs_i.size
    i0 = max(float(obs_i[0]), 1.0)
    r0 = max(float(obs_r[0]), 0.0)

    def residual(p):
        sim = simulate_sir(p[0], p[1], population, i0, r0, n_points)
        return np.concatenate([sim[:, 1] - obs_i, sim[:, 2] - obs_r])

    def predict(p):
        sim = simulate_sir(p[0], p[1], population, i0, r0, n_points)
        return sim[:, 1] + sim[:, 2]

    return _run_fit("SIR", ["beta", "gamma"], [0.3, 0.1], [1e-6, 1e-6], [5.0, 5.0],
                    residual, predict)


def estimate_seir(infected, recovered, exposed, population: float) -> FitResult:
    """Fit SEIR parameters beta, sigma and gamma to infections and removals."""
    obs_i = _clean(infected)
    obs_r = _clean(recovered)
    obs_e = _clean(exposed)
    n_points = obs_i.size
    e0 = max(float(obs_e[0]), 0.0)
    i0 = max(float(obs_i[0]), 1.0)
    r0 = max(float(obs_r[0]), 0.0)

    def residual(p):
        sim = simulate_seir(p[0], p[1], p[2], population, e0, i0, r0, n_points)
        return np.concatenate([sim[:, 2] - obs_i, sim[:, 3] - obs_r])

    def predict(p):
        sim = simulate_seir(p[0], p[1], p[2], population, e0, i0, r0, n_points)
        return sim[:, 2] + sim[:, 3]

    return _run_fit("SEIR", ["beta", "sigma", "gamma"], [0.3, 0.2, 0.1],
                    [1e-6, 1e-6, 1e-6], [5.0, 5.0, 5.0], residual, predict)


def write_estimation_report(
    fits: Sequence[FitResult],
    observed_cumulative,
    path: Union[str, Path],
    population: float,
) -> None:
    """Write fitted parameters, standard errors and fit errors to a text file."""
    observed = _clean(observed_cumulative)
    lines = [
        "Parameter estimation results (least-squares fit to Hubei COVID-19 data)",
        f"Population N = {population:,.0f}",
        f"Observation window: {observed.size} days",
        "Target series: cumulative confirmed cases (I + R); SIR and SEIR also fit I and R.",
        "",
    ]
    for fit in fits:
        rmse, mae = rmse_mae(observed, fit.predicted_cumulative)
        lines.append(f"[{fit.model}]")
        for name, value in fit.parameters.items():
            error = fit.std_errors.get(name, float("nan"))
            lines.append(f"  {name} = {value:.6g} +/- {error:.3g}")
        if "beta" in fit.parameters and "gamma" in fit.parameters and fit.parameters["gamma"] > 0:
            lines.append(f"  beta/gamma = {fit.parameters['beta'] / fit.parameters['gamma']:.4f}")
        lines.append(f"  optimiser success = {fit.success} ({fit.message})")
        lines.append(f"  RMSE = {rmse:.4f}   MAE = {mae:.4f}   (cumulative cases)")
        lines.append("")
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines), encoding="utf-8")
