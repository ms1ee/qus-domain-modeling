"""Susceptible-Infectious (SI) epidemic model.

Equations (contact-based form with contact rate r):
    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
"""

from __future__ import annotations

import numpy as np

from models.base import (
    EpidemicModel,
    check_closed_population,
    check_non_negative,
    merge_config,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel(EpidemicModel):
    """SI model simulated with a fixed-step RK4 integrator.

    Config keys: N, beta, r, S0, I0, days, dt.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        super().__init__("SI", cfg["N"], cfg["days"], cfg["dt"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.r = check_non_negative("r", cfg["r"])
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        check_closed_population(self.S0 + self.I0, self.N, "SI model")

    @property
    def transmission_rate(self) -> float:
        """Transmission rate beta."""
        return self.beta

    @property
    def contact_rate(self) -> float:
        """Contact rate r."""
        return self.r

    def derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations for state [S, I]."""
        susceptible, infected = y
        new_infections = self.beta * self.r * susceptible * infected / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns:
            dict with keys "S" and "I": arrays with one value per day,
            from day 0 to day ``days`` inclusive.
        """
        trajectory = rk4_integrate(
            self.derivatives, [self.S0, self.I0], self.days, self.steps_per_day
        )
        return {"S": trajectory[:, 0].copy(), "I": trajectory[:, 1].copy()}
