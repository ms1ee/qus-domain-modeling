"""Classic SI (Susceptible-Infectious) model integrated with Euler's method."""

import numpy as np

from models.numerics import (
    integrate_euler,
    require_non_negative,
    require_positive_finite,
    require_positive_int,
    steps_per_day,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N and dI/dt = beta*r*S*I/N.

    beta is the transmission probability per contact and r the contact rate,
    so beta*r is the effective transmission coefficient.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.N = require_positive_finite("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive_finite("dt", cfg["dt"])
        steps_per_day(self.dt)
        if self.S0 + self.I0 > self.N * (1.0 + 1e-9):
            raise ValueError(
                f"S0 + I0 ({self.S0 + self.I0}) must not exceed N ({self.N})"
            )

    @property
    def transmission_coefficient(self):
        """Effective transmission coefficient beta * r."""
        return self.beta * self.r

    def run_simulation(self):
        """Integrate the model.

        Returns a dict with keys "S" and "I": numpy arrays with one value per
        day from day 0 to day ``days`` (days + 1 entries).
        """
        k = self.transmission_coefficient / self.N

        def rhs(state):
            s, i = state
            flow = k * s * i
            return np.array([-flow, flow])

        trajectory = integrate_euler(rhs, [self.S0, self.I0], self.days, self.dt)
        return {"S": trajectory[:, 0].copy(), "I": trajectory[:, 1].copy()}
