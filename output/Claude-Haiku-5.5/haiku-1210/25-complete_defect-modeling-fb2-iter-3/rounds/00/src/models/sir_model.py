"""SIR (Susceptible-Infectious-Recovered) epidemic model."""

from __future__ import annotations

import numpy as np

from models.base import EpidemicModel, merge_config
from validation import check_integer, check_non_negative, check_positive


class SIRModel(EpidemicModel):
    """Frequency-dependent SIR model:

        dS/dt = -beta * S * I / N
        dI/dt = beta * S * I / N - gamma * I
        dR/dt = gamma * I

    The basic reproduction number is R0 = beta / gamma.
    """

    DEFAULTS = {"N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9990, "I0": 10,
                "R0": 0, "days": 100, "dt": 1.0}

    def __init__(self, config=None) -> None:
        cfg = merge_config(self.DEFAULTS, config)
        population = check_integer("N", cfg["N"], minimum=1)
        self.beta = check_non_negative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.initial_susceptible = check_integer("S0", cfg["S0"], minimum=0)
        self.initial_infectious = check_integer("I0", cfg["I0"], minimum=0)
        self.initial_recovered = check_integer("R0", cfg["R0"], minimum=0)
        if self.initial_susceptible + self.initial_infectious + self.initial_recovered != population:
            raise ValueError("S0 + I0 + R0 must equal N")
        days = check_integer("days", cfg["days"], minimum=1)
        super().__init__("SIR", population, days, cfg["dt"])
        self.N = population
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivative(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        s, i, _r = y
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self) -> dict:
        """Integrate the model and return daily arrays under keys "S", "I" and "R"."""
        history = self.integrate(self._derivative, [self.initial_susceptible,
                                                    self.initial_infectious,
                                                    self.initial_recovered])
        return {"S": history[:, 0], "I": history[:, 1], "R": history[:, 2]}
