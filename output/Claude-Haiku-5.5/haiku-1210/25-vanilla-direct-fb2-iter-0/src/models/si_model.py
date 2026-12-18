"""SI (Susceptible-Infectious) model.

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

from __future__ import annotations

import numpy as np

from common_utils import get_logger
from models._numerics import rk4_integrate
from models._validation import (
    check_initial_conditions,
    check_initial_value,
    check_non_negative,
    check_population,
    check_rate,
    check_time,
    merge_config,
    resolve_s0,
)
from settings import SI_DEFAULTS

logger = get_logger()


class SIModel:
    """SI model with validated parameters and RK4 integration."""

    def __init__(self, config=None):
        cfg = merge_config(SI_DEFAULTS, config)
        self.N = check_population(cfg["N"])
        self.beta = check_rate("beta", cfg["beta"])
        self.r = check_non_negative("r", cfg["r"])
        self.I0 = check_initial_value("I0", cfg["I0"])
        self.S0 = resolve_s0(cfg, self.N, ["I0"], config)
        check_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0})
        self.days, self.dt = check_time(cfg["days"], cfg["dt"])
        logger.debug("SI model initialised: N=%s beta=%s r=%s", self.N, self.beta, self.r)

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays 'time', 'S', 'I' (one value per day)."""
        effective_rate = self.beta * self.r
        population = self.N

        def rhs(y: np.ndarray) -> np.ndarray:
            s, i = y
            new_infections = effective_rate * s * i / population
            return np.array([-new_infections, new_infections])

        y0 = np.array([self.S0, self.I0], dtype=float)
        out = rk4_integrate(rhs, y0, self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": out[:, 0],
            "I": out[:, 1],
        }
