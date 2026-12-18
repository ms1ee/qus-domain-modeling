"""Susceptible-Infectious (SI) model with contact-based transmission."""

import numpy as np

from models.base import (EpidemicModel, merge_config, require_population_sum,
                         require_positive)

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
    """SI model: dS/dt = -beta*r*S*I/N and dI/dt = beta*r*S*I/N."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        population = require_positive("N", cfg["N"])
        self.beta = require_positive("beta", cfg["beta"])
        self.r = require_positive("r", cfg["r"])
        s0 = require_positive("S0", cfg["S0"], allow_zero=True)
        i0 = require_positive("I0", cfg["I0"], allow_zero=True)
        require_population_sum(population, {"S0": s0, "I0": i0})
        super().__init__("SI", population, cfg["days"], cfg["dt"])
        self.N = population
        self.S0 = s0
        self.I0 = i0
        # Effective per-day contact transmission rate.
        self.transmission_rate = self.beta * self.r

    def _deriv(self, y):
        """Right-hand side of the SI equations."""
        s, i = y
        new_infections = self.transmission_rate * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with numpy arrays "S" and "I" (one value per day,
        day 0 to day ``days``).
        """
        traj = self.integrate(self._deriv, [self.S0, self.I0])
        return {"S": traj[:, 0], "I": traj[:, 1]}
