"""SI (Susceptible-Infectious) epidemic model."""

from __future__ import annotations

import numpy as np

from models.base import EpidemicModel, merge_config
from validation import check_integer, check_non_negative


class SIModel(EpidemicModel):
    """SI model with frequency-dependent contact:

        dS/dt = -beta * r * S * I / N
        dI/dt = +beta * r * S * I / N
    """

    DEFAULTS = {"N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1,
                "days": 200, "dt": 1.0}

    def __init__(self, config=None) -> None:
        cfg = merge_config(self.DEFAULTS, config)
        population = check_integer("N", cfg["N"], minimum=1)
        self.beta = check_non_negative("beta", cfg["beta"])
        self.contact_rate = check_non_negative("r", cfg["r"])
        self.initial_susceptible = check_integer("S0", cfg["S0"], minimum=0)
        self.initial_infectious = check_integer("I0", cfg["I0"], minimum=0)
        if self.initial_susceptible + self.initial_infectious > population:
            raise ValueError("S0 + I0 must not exceed N")
        days = check_integer("days", cfg["days"], minimum=1)
        super().__init__("SI", population, days, cfg["dt"])
        self.N = population

    def _derivative(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        s, i = y
        infection = self.beta * self.contact_rate * s * i / self.N
        return np.array([-infection, infection])

    def run_simulation(self) -> dict:
        """Integrate the model and return daily arrays under keys "S" and "I"."""
        history = self.integrate(self._derivative,
                                 [self.initial_susceptible, self.initial_infectious])
        return {"S": history[:, 0], "I": history[:, 1]}
