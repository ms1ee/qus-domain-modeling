"""SIR (Susceptible-Infectious-Recovered) epidemic model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta / gamma.
"""

from __future__ import annotations

import numpy as np

from .ode_utils import integrate_rk4
from .validation import (check_days, check_dt, check_nonnegative,
                         check_population, check_positive)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,     # None -> N - I0 - R0
    "I0": 1,
    "R0": 0,        # initial number of recovered individuals
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR model with RK4 integration and parameter validation.

    Invalid parameters (negative beta, zero or negative gamma, inconsistent
    initial conditions) raise ValueError from the constructor.
    """

    def __init__(self, config=None):
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        self.name = "SIR"
        self.N = int(check_positive("N", cfg["N"]))
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = float(self.N - self.I0 - self.R0)
        else:
            self.S0 = check_nonnegative("S0", cfg["S0"])
        check_population(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivatives(self, _t, y):
        """Right-hand side of the SIR equations."""
        susceptible, infectious, _recovered = y
        infection = self.beta * susceptible * infectious / self.N
        recovery = self.gamma * infectious
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self) -> dict:
        """Simulate the model; returns daily arrays under "S", "I" and "R"."""
        trajectory = integrate_rk4(self._derivatives,
                                   [self.S0, self.I0, self.R0],
                                   self.days, self.dt)
        return {"S": trajectory[:, 0], "I": trajectory[:, 1],
                "R": trajectory[:, 2]}
