"""SIR (Susceptible-Infectious-Recovered) model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma.
"""

import numpy as np

from .base import Model, default_susceptible, integrate_rk4, merge_config
from .validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel(Model):
    """Deterministic SIR model with parameter validation and edge-case handling."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        if cfg["S0"] is None:
            cfg["S0"] = default_susceptible(cfg["N"], cfg["I0"], cfg["R0"])
        validator = ParameterValidator(cfg, "SIR")
        validator.population("N")
        validator.time_parameters("days", "dt")
        validator.nonnegative(["beta", "gamma", "S0", "I0", "R0"])
        validator.rate_range(["beta", "gamma"], upper=1.0)
        validator.nonzero_divisor("gamma", "R0 = beta/gamma is undefined and recovery never occurs")
        validator.initial_sum(["S0", "I0", "R0"], "N")
        validator.raise_if_invalid()
        super().__init__("SIR", cfg["days"], cfg["dt"])
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.initial_recovered = float(cfg["R0"])
        self.basic_reproduction_number = self.beta / self.gamma

    def _rhs(self, y):
        """Right-hand side of the SIR equations."""
        s, i, r = y
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with "S", "I" and "R" arrays, one value per day from day 0 to day `days`.
        """
        out = integrate_rk4(self._rhs, [self.S0, self.I0, self.initial_recovered],
                            self.simulation_days, self.steps_per_day)
        return {"S": out[:, 0].copy(), "I": out[:, 1].copy(), "R": out[:, 2].copy()}
