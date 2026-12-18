"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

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
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
}


class SEIRModel:
    """SEIR model with frequency-dependent transmission.

    dS = -beta*S*I/N
    dE = beta*S*I/N - sigma*E
    dI = sigma*E - gamma*I
    dR = gamma*I
    """

    def __init__(self, config=None):
        user = dict(config or {})
        merged = dict(DEFAULT_CONFIG)
        merged.update(user)
        if "S0" not in user:
            # Derive the susceptible count from N when it is not given explicitly.
            merged["S0"] = merged["N"] - merged["E0"] - merged["I0"] - merged["R0"]
        self.config = merged
        self._validate()
        self.N = float(merged["N"])
        self.beta = float(merged["beta"])
        self.sigma = float(merged["sigma"])
        self.gamma = float(merged["gamma"])
        self.S0 = float(merged["S0"])
        self.E0 = float(merged["E0"])
        self.I0 = float(merged["I0"])
        self.R0_init = float(merged["R0"])
        self.days = int(merged["days"])
        self.dt = float(merged["dt"])
        self.R0_basic = self.beta / self.gamma
        self.S = None
        self.E = None
        self.I = None
        self.R = None
        self.time = None

    def _validate(self):
        """Check parameter validity and raise ValueError on invalid input."""
        c = self.config
        require_positive("N", c["N"])
        require_nonnegative("beta", c["beta"])
        require_positive("sigma", c["sigma"])
        require_positive("gamma", c["gamma"])
        for key in ("S0", "E0", "I0", "R0"):
            require_nonnegative(key, c[key])
        require_sum(
            "S0 + E0 + I0 + R0",
            {"S0": c["S0"], "E0": c["E0"], "I0": c["I0"], "R0": c["R0"]},
            c["N"],
        )
        require_int_at_least("days", c["days"], 1)
        require_positive("dt", c["dt"])

    def _derivative(self, y):
        """Right-hand side of the SEIR equations."""
        S, E, I, _ = y
        infection = self.beta * S * I / self.N
        return np.array(
            [
                -infection,
                infection - self.sigma * E,
                self.sigma * E - self.gamma * I,
                self.gamma * I,
            ]
        )

    def run_simulation(self):
        """Run the simulation and return daily arrays plus the basic reproduction number."""
        traj = rk4_integrate(
            self._derivative,
            np.array([self.S0, self.E0, self.I0, self.R0_init], dtype=float),
            self.days,
            self.dt,
        )
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.R = traj[:, 3].copy()
        self.time = np.arange(self.days + 1, dtype=float)
        return {
            "S": self.S.copy(),
            "E": self.E.copy(),
            "I": self.I.copy(),
            "R": self.R.copy(),
            "time": self.time.copy(),
            "R0_basic": float(self.R0_basic),
        }
