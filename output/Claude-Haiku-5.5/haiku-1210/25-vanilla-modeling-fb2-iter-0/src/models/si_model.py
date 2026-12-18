"""SI (Susceptible-Infectious) model with contact rate r.

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from .base import Model, default_susceptible, integrate_rk4, merge_config
from .validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": None,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel(Model):
    """Deterministic SI model integrated with fixed-step RK4."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        if cfg["S0"] is None:
            cfg["S0"] = default_susceptible(cfg["N"], cfg["I0"])
        validator = ParameterValidator(cfg, "SI")
        validator.population("N")
        validator.time_parameters("days", "dt")
        validator.nonnegative(["beta", "r", "S0", "I0"])
        validator.initial_sum(["S0", "I0"], "N")
        validator.raise_if_invalid()
        super().__init__("SI", cfg["days"], cfg["dt"])
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])

    def _rhs(self, y):
        """Right-hand side of the SI equations."""
        s, i = y
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with "S" and "I" arrays, one value per day from day 0 to day `days`.
        """
        out = integrate_rk4(self._rhs, [self.S0, self.I0],
                            self.simulation_days, self.steps_per_day)
        return {"S": out[:, 0].copy(), "I": out[:, 1].copy()}
