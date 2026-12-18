"""Susceptible-Infectious-Recovered (SIR) model.

Discrete time-step update (one step per dt):
    new_inf = beta * S * I / N * dt
    new_rec = gamma * I * dt
"""

import numpy as np

from models.common import (check_population, check_rates, check_time, euler_integrate,
                           get_float, merge_config)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model. The config key ``R0`` is the initial recovered count."""

    def __init__(self, config=None):
        self.config = merge_config(DEFAULT_CONFIG, config)
        cfg = self.config
        self.N = get_float(cfg, "N")
        self.beta = get_float(cfg, "beta")
        self.gamma = get_float(cfg, "gamma")
        self.S0 = get_float(cfg, "S0")
        self.I0 = get_float(cfg, "I0")
        self.R0 = get_float(cfg, "R0")
        self.dt = get_float(cfg, "dt")
        self.days = check_time(get_float(cfg, "days"), self.dt)
        self._validate()

    def _validate(self):
        """Check populations and rates; raises ValueError on invalid input.

        The recovery rate must be strictly positive because R0 = beta / gamma.
        """
        check_population(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        check_rates({"beta": self.beta, "gamma": self.gamma})
        if self.gamma <= 0:
            raise ValueError("gamma (recovery rate) must be positive")

    def basic_reproduction_number(self):
        """Return the basic reproduction number R0 = beta / gamma."""
        if self.gamma <= 0:
            raise ValueError("gamma must be positive to compute R0")
        return self.beta / self.gamma

    def _derivative(self, y):
        """Per-day change of the SIR compartments for state y = [S, I, R]."""
        s, i, _ = y
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with numpy arrays "S", "I", "R" (one value per day from day 0
            to ``days``) and "time".
        """
        states = euler_integrate(self._derivative, [self.S0, self.I0, self.R0],
                                 self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": states[:, 0].copy(),
            "I": states[:, 1].copy(),
            "R": states[:, 2].copy(),
        }
