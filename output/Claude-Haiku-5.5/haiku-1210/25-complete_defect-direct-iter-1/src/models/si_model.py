"""Susceptible-Infectious (SI) model.

Frequency-dependent contact form for a closed population N:
    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
where r is the contact rate and beta the transmission probability per contact.
"""

import numpy as np

from models.numerics import (check_population, merge_config, rk4_daily,
                             steps_per_day, validate_days, validate_non_negative,
                             validate_positive)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": None,      # None -> N - I0
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """SI epidemic model integrated with a daily-output RK4 solver."""

    def __init__(self, config=None):
        """Create the model. config keys: N, beta, r, S0, I0, days, dt."""
        cfg = merge_config(DEFAULT_CONFIG, config)
        if cfg["S0"] is None:
            cfg["S0"] = cfg["N"] - cfg["I0"]
        self.config = cfg
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self._validate()

    def _validate(self):
        """Parameter validity checks; raises ValueError on invalid input."""
        validate_positive("N", self.N)
        validate_non_negative("beta", self.beta)
        validate_non_negative("r", self.r)
        validate_non_negative("S0", self.S0)
        validate_non_negative("I0", self.I0)
        check_population(self.S0 + self.I0, self.N, "S0 + I0")
        self.days = validate_days(self.days)
        steps_per_day(self.dt)

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with numpy arrays "S" and "I", one value per day from
        day 0 to day `days` (length days + 1).
        """
        rate = self.beta * self.r / self.N

        def rhs(y):
            s_val, i_val = y
            new_infections = rate * s_val * i_val
            return np.array([-new_infections, new_infections])

        out = rk4_daily(rhs, [self.S0, self.I0], self.days, self.dt)
        return {"S": out[:, 0].copy(), "I": out[:, 1].copy()}
