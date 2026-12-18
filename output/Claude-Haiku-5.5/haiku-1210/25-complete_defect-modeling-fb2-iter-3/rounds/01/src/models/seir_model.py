"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model."""

from __future__ import annotations

import logging

import numpy as np

from models.base import EpidemicModel, merge_config
from validation import check_integer, check_non_negative, check_positive

logger = logging.getLogger(__name__)


def explicit_euler_daily(derivative, initial_state, days: int,
                         steps_per_day: int) -> np.ndarray:
    """Integrate an ODE with the explicit Euler scheme and sample the state each day.

    Returns an array of shape (days + 1, n_states). Negative values caused by
    round-off are clipped to zero.
    """
    state = np.asarray(initial_state, dtype=float).copy()
    if state.ndim != 1 or not np.all(np.isfinite(state)):
        raise ValueError("initial state must be a finite one-dimensional vector")
    if np.any(state < 0):
        raise ValueError("initial state must be non-negative")
    h = 1.0 / steps_per_day
    history = np.empty((days + 1, state.size), dtype=float)
    history[0] = state
    t = 0.0
    for step in range(1, days * steps_per_day + 1):
        state = np.maximum(state + h * derivative(t, state), 0.0)
        t = step * h
        if step % steps_per_day == 0:
            history[step // steps_per_day] = state
    return history


class SEIRModel(EpidemicModel):
    """Frequency-dependent SEIR model:

        dS/dt = -beta * S * (I + k*E) / N
        dE/dt = beta * S * (I + k*E) / N - sigma * E
        dI/dt = sigma * E - gamma * I
        dR/dt = gamma * I

    The system is advanced with the explicit Euler scheme using the step
    h = dt (1 / steps per day). ``latent_infectiousness`` (k) is an optional
    extension: k = 0 means exposed individuals are not infectious (standard SEIR),
    k = 1 means they transmit like infectious individuals.
    The basic reproduction number is R0 = beta / gamma.
    """

    DEFAULTS = {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1,
        "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "latent_infectiousness": 0.0,
    }

    def __init__(self, config=None) -> None:
        cfg = merge_config(self.DEFAULTS, config)
        population = check_integer("N", cfg["N"], minimum=1)
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.initial_exposed = check_integer("E0", cfg["E0"], minimum=0)
        self.initial_infectious = check_integer("I0", cfg["I0"], minimum=0)
        self.initial_recovered = check_integer("R0", cfg["R0"], minimum=0)
        if cfg["S0"] is None:
            self.initial_susceptible = population - (self.initial_exposed
                                                     + self.initial_infectious
                                                     + self.initial_recovered)
        else:
            self.initial_susceptible = check_integer("S0", cfg["S0"], minimum=0)
        total = (self.initial_susceptible + self.initial_exposed
                 + self.initial_infectious + self.initial_recovered)
        if total != population:
            raise ValueError("S0 + E0 + I0 + R0 must equal N")
        self.latent_infectiousness = check_non_negative(
            "latent_infectiousness", cfg["latent_infectiousness"])
        days = check_integer("days", cfg["days"], minimum=1)
        super().__init__("SEIR", population, days, cfg["dt"])
        self.N = population
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivative(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        s, e, i, _r = y
        force = self.beta * s * (i + self.latent_infectiousness * e) / self.N
        progression = self.sigma * e
        recovery = self.gamma * i
        return np.array([-force, force - progression, progression - recovery, recovery])

    def run_simulation(self) -> dict:
        """Simulate the model; return daily arrays S, E, I, R, the day axis and R0."""
        history = explicit_euler_daily(self._derivative,
                                       [self.initial_susceptible,
                                        self.initial_exposed,
                                        self.initial_infectious,
                                        self.initial_recovered],
                                       self.simulation_days, self.steps_per_day)
        return {
            "S": history[:, 0],
            "E": history[:, 1],
            "I": history[:, 2],
            "R": history[:, 3],
            "time": self.time_axis(),
            "R0_basic": float(self.basic_reproduction_number),
        }
