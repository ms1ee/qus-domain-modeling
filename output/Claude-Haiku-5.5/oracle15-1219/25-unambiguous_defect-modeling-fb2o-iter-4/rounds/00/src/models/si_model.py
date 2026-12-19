"""SI (Susceptible-Infectious) epidemic model."""

import numpy as np

from ._common import (
    build_config,
    integrate_daily,
    require_integer,
    require_number,
    require_split,
    steps_per_day,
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


def si_rhs(population, beta, contact_rate):
    """Return dy/dt for the SI system with state y = [S, I]."""

    def rhs(y):
        s, i = y
        new_infections = beta * contact_rate * s * i / population
        return np.array([-new_infections, new_infections])

    return rhs


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N."""

    def __init__(self, config=None):
        cfg = build_config(DEFAULT_CONFIG, config)
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self._validate()

    def _validate(self):
        """Check parameters and convert them to numeric types."""
        self.N = require_number("N", self.N, 0, strict=True)
        self.beta = require_number("beta", self.beta, 0)
        self.r = require_number("r", self.r, 0)
        self.S0 = require_number("S0", self.S0, 0)
        self.I0 = require_number("I0", self.I0, 0)
        self.days = require_integer("days", self.days, 1)
        steps_per_day(self.dt)
        self.dt = require_number("dt", self.dt, 0, strict=True)
        require_split(self.N, {"S0": self.S0, "I0": self.I0})

    def run_simulation(self):
        """Integrate the model; returns arrays "S", "I" (one value per day) and "time"."""
        self._validate()
        rhs = si_rhs(self.N, self.beta, self.r)
        traj = integrate_daily(rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "time": np.arange(self.days + 1),
        }
