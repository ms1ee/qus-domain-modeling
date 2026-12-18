"""Susceptible-Infectious-Recovered (SIR) model."""

import numpy as np

from models.base import (EpidemicModel, merge_config, require_population_sum,
                         require_positive)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel(EpidemicModel):
    """SIR model with frequency-dependent transmission beta*S*I/N."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        population = require_positive("N", cfg["N"])
        self.beta = require_positive("beta", cfg["beta"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        s0 = require_positive("S0", cfg["S0"], allow_zero=True)
        i0 = require_positive("I0", cfg["I0"], allow_zero=True)
        # "R0" in the configuration is the initial number of recovered people.
        initial_recovered = require_positive("R0", cfg["R0"], allow_zero=True)
        require_population_sum(population, {"S0": s0, "I0": i0,
                                            "R0": initial_recovered})
        super().__init__("SIR", population, cfg["days"], cfg["dt"])
        self.N = population
        self.S0 = s0
        self.I0 = i0
        self.initial_recovered = initial_recovered
        # Basic reproduction number as defined by the PRD: R0 = beta / gamma.
        self.basic_reproduction_number = self.beta / self.gamma

    def _deriv(self, y):
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections,
                         new_infections - recoveries,
                         recoveries])

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with numpy arrays "S", "I", "R" (one value per day).
        """
        traj = self.integrate(self._deriv,
                              [self.S0, self.I0, self.initial_recovered])
        return {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]}
