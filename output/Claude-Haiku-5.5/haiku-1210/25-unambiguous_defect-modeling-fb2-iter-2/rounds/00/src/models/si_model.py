"""Classic SI (Susceptible-Infectious) epidemic model."""

import numpy as np

from models.numerics import integrate_daily, merge_config, require_days, require_number

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI model with contact-based incidence.

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
    """

    def __init__(self, config=None):
        self.config = merge_config(DEFAULT_CONFIG, config)
        for key, value in self.config.items():
            setattr(self, key, value)

    def validate(self):
        """Check parameter validity and convert values to numbers.

        Raises:
            ValueError: if any parameter is invalid.
        """
        self.N = require_number("N", self.N, 0, strict_min=True)
        self.beta = require_number("beta", self.beta, 0)
        self.r = require_number("r", self.r, 0)
        self.S0 = require_number("S0", self.S0, 0)
        self.I0 = require_number("I0", self.I0, 0)
        if self.S0 + self.I0 > self.N:
            raise ValueError("S0 + I0 must not exceed N")
        self.days = require_days(self.days)
        self.dt = require_number("dt", self.dt, 0, strict_min=True)

    def run_simulation(self):
        """Integrate the model.

        Returns:
            dict with keys "S" and "I": numpy arrays with one value per day
            from day 0 to day ``days``.
        """
        self.validate()
        N = self.N
        contact_rate = self.beta * self.r

        def rhs(y):
            S, I = y
            new_infections = contact_rate * S * I / N
            return np.array([-new_infections, new_infections])

        trajectory = integrate_daily(rhs, [self.S0, self.I0], self.days, self.dt)
        return {"S": trajectory[:, 0].copy(), "I": trajectory[:, 1].copy()}
