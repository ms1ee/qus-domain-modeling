"""Susceptible-Infectious-Recovered (SIR) epidemic model (PRD Section 2.1)."""

import numpy as np

from models.integrator import integrate
from validation import require_days, require_range, require_time_step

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


class SIRModel:
    """SIR model with transmission rate beta and recovery rate gamma.

    The config key "R0" is the initial number of recovered individuals. The basic
    reproduction number beta/gamma is exposed as ``basic_reproduction_number``.
    Invalid parameters raise ValueError: negative beta, non-positive gamma (a zero
    recovery rate makes R0 undefined), negative counts or inconsistent initial totals.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = require_range("N", cfg["N"], low=1)
        self.beta = require_range("beta", cfg["beta"], low=0)
        self.gamma = require_range("gamma", cfg["gamma"], low=0)
        if self.gamma <= 0:
            raise ValueError(
                f"gamma must be positive (zero recovery rate gives undefined R0), "
                f"got {self.gamma}")
        self.I0 = require_range("I0", cfg["I0"], low=0)
        self.initial_recovered = require_range("R0", cfg["R0"], low=0)
        if cfg["S0"] is None:
            self.S0 = self.N - self.I0 - self.initial_recovered
        else:
            self.S0 = require_range("S0", cfg["S0"], low=0)
        if self.S0 + self.I0 + self.initial_recovered > self.N * (1 + 1e-9):
            raise ValueError("initial S + I + R exceeds N")
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma

    def _rhs(self, t, y):
        """Right-hand side of the SIR system."""
        s_val, i_val, _ = y
        new_infections = self.beta * s_val * i_val / self.N
        return np.array([-new_infections,
                         new_infections - self.gamma * i_val,
                         self.gamma * i_val])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with numpy arrays "S", "I", "R" (one value per day, day 0..days).
        """
        traj = integrate(self._rhs,
                         [self.S0, self.I0, self.initial_recovered],
                         self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy(), "R": traj[:, 2].copy()}
