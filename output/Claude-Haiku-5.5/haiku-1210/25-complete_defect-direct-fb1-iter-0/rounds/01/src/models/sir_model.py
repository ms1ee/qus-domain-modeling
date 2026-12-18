"""Susceptible-Infectious-Recovered (SIR) model."""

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
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model: dS = -beta*S*I/N, dI = beta*S*I/N - gamma*I, dR = gamma*I.

    The config key R0 is the initial recovered count. The basic reproduction
    number beta/gamma is stored in `basic_reproduction_number`.
    """

    def __init__(self, config=None):
        user = dict(config or {})
        merged = dict(DEFAULT_CONFIG)
        merged.update(user)
        if "S0" not in user:
            # Derive the susceptible count from N when it is not given explicitly.
            merged["S0"] = merged["N"] - merged["I0"] - merged["R0"]
        self.config = merged
        self._validate()
        self.N = float(merged["N"])
        self.beta = float(merged["beta"])
        self.gamma = float(merged["gamma"])
        self.S0 = float(merged["S0"])
        self.I0 = float(merged["I0"])
        self.R0_init = float(merged["R0"])
        self.days = int(merged["days"])
        self.dt = float(merged["dt"])
        self.basic_reproduction_number = self.beta / self.gamma
        self.S = None
        self.I = None
        self.R = None

    def _validate(self):
        """Check parameter validity and raise ValueError on invalid input."""
        c = self.config
        require_positive("N", c["N"])
        require_nonnegative("beta", c["beta"])
        require_positive("gamma", c["gamma"])
        require_nonnegative("S0", c["S0"])
        require_nonnegative("I0", c["I0"])
        require_nonnegative("R0", c["R0"])
        require_sum("S0 + I0 + R0", {"S0": c["S0"], "I0": c["I0"], "R0": c["R0"]}, c["N"])
        require_int_at_least("days", c["days"], 1)
        require_positive("dt", c["dt"])

    def _derivative(self, y):
        """Right-hand side of the SIR equations."""
        S, I, _ = y
        infection = self.beta * S * I / self.N
        return np.array([-infection, infection - self.gamma * I, self.gamma * I])

    def run_simulation(self):
        """Run the simulation and return daily S, I and R arrays."""
        traj = rk4_integrate(
            self._derivative,
            np.array([self.S0, self.I0, self.R0_init], dtype=float),
            self.days,
            self.dt,
        )
        self.S = traj[:, 0].copy()
        self.I = traj[:, 1].copy()
        self.R = traj[:, 2].copy()
        return {"S": self.S.copy(), "I": self.I.copy(), "R": self.R.copy()}
