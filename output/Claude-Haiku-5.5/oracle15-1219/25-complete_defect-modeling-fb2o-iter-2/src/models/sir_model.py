"""Susceptible-Infectious-Recovered (SIR) model.

Dynamics (population counts, mass-action incidence):
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
The basic reproduction number is R0 = beta / gamma.
"""

from __future__ import annotations

import numpy as np

from models.numerics import (check_population_sum, merge_config, require_days,
                             require_dt, require_nonnegative, require_positive,
                             rk4_integrate)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,          # initial number of recovered individuals
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """Deterministic SIR model integrated with fixed-step RK4."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = int(require_positive("N", cfg["N"]))
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.S0 = require_nonnegative("S0", cfg["S0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.initial_recovered = require_nonnegative("R0", cfg["R0"])
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        check_population_sum(self.N, {"S0": self.S0, "I0": self.I0,
                                      "R0": self.initial_recovered})
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivative(self, y):
        """Right-hand side of the SIR equations."""
        susceptible, infected, _ = y
        new_infections = self.beta * susceptible * infected / self.N
        recoveries = self.gamma * infected
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self) -> dict:
        """Integrate from day 0 to ``days``; returns arrays S, I, R."""
        y0 = [self.S0, self.I0, self.initial_recovered]
        traj = rk4_integrate(self._derivative, y0, self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy(), "R": traj[:, 2].copy()}
