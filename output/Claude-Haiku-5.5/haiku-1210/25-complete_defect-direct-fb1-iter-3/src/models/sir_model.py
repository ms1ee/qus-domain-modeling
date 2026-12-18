"""Susceptible-Infectious-Recovered (SIR) model."""

import numpy as np

from models.numerics import (
    merge_config,
    rk4_integrate,
    validate_non_negative,
    validate_population,
    validate_positive,
    validate_time,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,  # None -> N - I0 - R0
    "I0": 1,
    "R0": 0,  # initial number of recovered individuals
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """Classic SIR model with mass-action (frequency-normalised) transmission.

    dS/dt = -beta * S * I / N
    dI/dt = beta * S * I / N - gamma * I
    dR/dt = gamma * I
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = validate_positive("N", cfg["N"])
        self.beta = validate_non_negative("beta", cfg["beta"])
        self.gamma = validate_positive("gamma", cfg["gamma"])
        self.I0 = validate_non_negative("I0", cfg["I0"])
        self.R0 = validate_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            cfg["S0"] = self.N - self.I0 - self.R0
        self.S0 = validate_non_negative("S0", cfg["S0"])
        validate_population(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        self.days, self.dt = validate_time(cfg["days"], cfg["dt"])
        self.config = cfg

    def basic_reproduction_number(self):
        """Return the basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def _derivative(self, y):
        """Right-hand side of the SIR equations."""
        S, I, _ = y
        new_infections = self.beta * S * I / self.N
        recoveries = self.gamma * I
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation and return daily S, I and R arrays."""
        arr = rk4_integrate(self._derivative,
                            [self.S0, self.I0, self.R0], self.days, self.dt)
        return {
            "S": arr[:, 0].copy(),
            "I": arr[:, 1].copy(),
            "R": arr[:, 2].copy(),
        }
