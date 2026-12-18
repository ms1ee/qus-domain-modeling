"""Susceptible-Infectious (SI) model."""

import numpy as np

from models.integrator import rk4_integrate
from validation import (
    require_int_at_least,
    require_nonnegative,
    require_positive,
    require_sum,
)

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
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N."""

    def __init__(self, config=None):
        user = dict(config or {})
        merged = dict(DEFAULT_CONFIG)
        merged.update(user)
        if "S0" not in user:
            # Derive the susceptible count from N when it is not given explicitly.
            merged["S0"] = merged["N"] - merged["I0"]
        self.config = merged
        self._validate()
        self.N = float(merged["N"])
        self.beta = float(merged["beta"])
        self.r = float(merged["r"])
        self.S0 = float(merged["S0"])
        self.I0 = float(merged["I0"])
        self.days = int(merged["days"])
        self.dt = float(merged["dt"])
        self.S = None
        self.I = None

    def _validate(self):
        """Check parameter validity and raise ValueError on invalid input."""
        c = self.config
        require_positive("N", c["N"])
        require_nonnegative("beta", c["beta"])
        require_nonnegative("r", c["r"])
        require_nonnegative("S0", c["S0"])
        require_nonnegative("I0", c["I0"])
        require_sum("S0 + I0", {"S0": c["S0"], "I0": c["I0"]}, c["N"])
        require_int_at_least("days", c["days"], 1)
        require_positive("dt", c["dt"])

    def _derivative(self, y):
        """Right-hand side of the SI equations."""
        S, I = y
        infection = self.beta * self.r * S * I / self.N
        return np.array([-infection, infection])

    def run_simulation(self):
        """Run the simulation and return daily S and I arrays (days 0..days)."""
        traj = rk4_integrate(
            self._derivative,
            np.array([self.S0, self.I0], dtype=float),
            self.days,
            self.dt,
        )
        self.S = traj[:, 0].copy()
        self.I = traj[:, 1].copy()
        return {"S": self.S.copy(), "I": self.I.copy()}
