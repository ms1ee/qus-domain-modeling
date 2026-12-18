"""Susceptible-Infectious-Recovered (SIR) model."""

import numpy as np

from .utils import (
    check_total,
    merge_config,
    require_days,
    require_non_negative,
    require_positive,
    require_time_step,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,   # None -> N - I0 - R0
    "I0": 1,
    "R0": 0,      # initial recovered count
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR model with mass-action incidence beta*S*I/N and recovery gamma*I.

    The basic reproduction number is ``beta / gamma``; it is exposed as the
    attribute ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        s0 = cfg["S0"]
        if s0 is None:
            s0 = self.N - self.I0 - self.R0
        self.S0 = require_non_negative("S0", s0)
        check_total(self.S0 + self.I0 + self.R0, self.N, "S0+I0+R0")
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivative(self, y):
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with keys "S", "I", "R": arrays with one value per day (day 0..days).
        """
        traj = rk4_integrate(self._derivative, [self.S0, self.I0, self.R0],
                             self.days, self.dt)
        self.solution = traj
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy(), "R": traj[:, 2].copy()}
