"""Shared infrastructure for the epidemic models.

Provides the base class, configuration merging helpers, validation hook and
two integrators: an explicit daily time-step scheme (used by the SI and SIR
models, as described in the PRD's time-step simulations) and an ODE integrator
built on ``scipy.integrate.solve_ivp`` (used by the other models).
"""

import logging

import numpy as np
from scipy.integrate import solve_ivp

from parameter_validator import ParameterValidator

logger = logging.getLogger(__name__)


class EpidemicModel:
    """Base class holding the attributes shared by all epidemic models.

    Attributes
    ----------
    name : str
        Human readable model name.
    simulation_days : int
        Number of simulated days; outputs cover day 0 to this value.
    time_step_days : float
        Time step in days used by the time-step integrator (or the maximum
        integration step for the ODE integrator).
    """

    def __init__(self, name, simulation_days, time_step_days):
        self.name = str(name)
        self.simulation_days = int(simulation_days)
        self.time_step_days = float(time_step_days)

    def run_simulation(self):
        """Run the simulation; implemented by subclasses."""
        raise NotImplementedError("Subclasses must implement run_simulation()")


def build_config(defaults, config=None, remainder=None):
    """Merge user configuration into the defaults.

    Parameters
    ----------
    defaults : dict
        Default parameter values.
    config : dict or None
        User supplied values that override the defaults.
    remainder : tuple(str, list[str]) or None
        ``(target, others)``: if ``target`` was not supplied by the user it is
        set to ``N - sum(others)``. This derives the susceptible count.
    """
    user = dict(config or {})
    cfg = dict(defaults)
    cfg.update(user)
    if remainder is not None:
        target, others = remainder
        if target not in user:
            try:
                cfg[target] = cfg["N"] - sum(cfg[key] for key in others)
            except (TypeError, KeyError):
                cfg[target] = None
    return cfg


def raise_on_invalid(validator):
    """Log warnings and raise ValueError if the validator found errors."""
    for message in validator.warnings:
        logger.warning(message)
    if not validator.isValid:
        raise ValueError("Invalid model parameters: " + validator.message())


def euler_daily(rhs, y0, days, dt):
    """Explicit time-step integration with one recorded value per day.

    The day is divided into ``steps`` equal sub-steps. ``steps`` is the
    number of steps that best matches the requested time step ``dt``. For
    ``dt`` = 1 (the default) each day is exactly one update.

    Parameters
    ----------
    rhs : callable
        Derivative function ``rhs(t, y)``.
    y0 : sequence of float
        Initial state.
    days : int
        Number of simulated days.
    dt : float
        Time step in days, in (0, 1].

    Returns
    -------
    numpy.ndarray
        Array of shape ``(days + 1, n_states)``; row ``d`` is the state at day ``d``.
    """
    steps = max(1, int(round(1.0 / float(dt))))
    step = 1.0 / steps
    state = np.asarray(y0, dtype=float).copy()
    output = np.zeros((int(days) + 1, state.size), dtype=float)
    output[0] = state
    for day in range(1, int(days) + 1):
        for _ in range(steps):
            state = state + step * np.asarray(rhs(float(day), state), dtype=float)
            state = np.clip(state, 0.0, None)
        output[day] = state
    return output


def integrate_daily(rhs, y0, days, max_step):
    """Integrate an ODE system and return the state at every integer day.

    Parameters
    ----------
    rhs : callable
        Right-hand side ``rhs(t, y)``.
    y0 : sequence of float
        Initial state.
    days : int
        Final time (days). Output has ``days + 1`` rows.
    max_step : float
        Maximum internal step size in days.

    Returns
    -------
    numpy.ndarray
        Array of shape ``(days + 1, n_states)``, clipped at zero.
    """
    t_eval = np.arange(days + 1, dtype=float)
    solution = solve_ivp(
        rhs,
        (0.0, float(days)),
        np.asarray(y0, dtype=float),
        t_eval=t_eval,
        method="LSODA",
        max_step=float(max_step),
        rtol=1e-8,
        atol=1e-10,
    )
    if not solution.success or solution.y.shape[1] != days + 1:
        raise RuntimeError(f"ODE integration failed: {solution.message}")
    return np.clip(solution.y.T, 0.0, None)
