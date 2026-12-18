"""SIR (Susceptible-Infectious-Recovered) model with parameter validation.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
    R0 = beta / gamma
"""

from __future__ import annotations

import numpy as np

from common_utils import get_logger
from models._numerics import rk4_integrate
from models._validation import (
    MAX_RATE,
    check_initial_conditions,
    check_initial_value,
    check_number,
    check_population,
    check_rate,
    check_time,
    merge_config,
    resolve_s0,
)
from settings import SIR_DEFAULTS

logger = get_logger()


class SIRModel:
    """SIR model. Invalid parameters raise ValueError with a descriptive message."""

    def __init__(self, config=None):
        cfg = merge_config(SIR_DEFAULTS, config)
        self.N = check_population(cfg["N"])
        # Negative beta is rejected here with a clear message.
        self.beta = check_rate("beta", cfg["beta"])

        gamma = check_number("gamma", cfg["gamma"])
        if gamma == 0:
            raise ValueError(
                "edge case: gamma=0 is not allowed because R0 = beta/gamma and the "
                "recovery term are undefined (division by zero); set gamma > 0"
            )
        if gamma < 0:
            raise ValueError(f"parameter error: 'gamma' must be positive, got {gamma:g}")
        if gamma > MAX_RATE:
            raise ValueError(
                f"out-of-range parameter: 'gamma'={gamma:g} exceeds the plausible upper bound {MAX_RATE:g}"
            )
        self.gamma = gamma

        self.I0 = check_initial_value("I0", cfg["I0"])
        self.initial_recovered = check_initial_value("R0", cfg["R0"])
        self.S0 = resolve_s0(cfg, self.N, ["I0", "R0"], config)
        check_initial_conditions(
            self.N, {"S0": self.S0, "I0": self.I0, "R0": self.initial_recovered}
        )
        self.days, self.dt = check_time(cfg["days"], cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma
        logger.debug("SIR model initialised: R0=%.4f", self.basic_reproduction_number)

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays 'time', 'S', 'I', 'R' (one value per day)."""
        beta, gamma, population = self.beta, self.gamma, self.N

        def rhs(y: np.ndarray) -> np.ndarray:
            s, i, _ = y
            new_infections = beta * s * i / population
            return np.array([-new_infections, new_infections - gamma * i, gamma * i])

        y0 = np.array([self.S0, self.I0, self.initial_recovered], dtype=float)
        out = rk4_integrate(rhs, y0, self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": out[:, 0],
            "I": out[:, 1],
            "R": out[:, 2],
            "R0_basic": float(self.basic_reproduction_number),
        }
