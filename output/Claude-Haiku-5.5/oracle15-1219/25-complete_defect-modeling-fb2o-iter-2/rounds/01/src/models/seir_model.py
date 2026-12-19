"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Dynamics (population counts), advanced with the explicit (forward Euler)
daily time-step scheme:
    dS/dt = -beta * S * (I + epsilon * E) / N
    dE/dt =  beta * S * (I + epsilon * E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
epsilon = 0 means exposed individuals are not infectious (default); a value
greater than 0 gives infectiousness during the incubation (latent) period.
The basic reproduction number is R0 = beta / gamma.
"""

from __future__ import annotations

import numpy as np

from models.numerics import (check_population_sum, merge_config, require_days,
                             require_dt, require_nonnegative, require_positive)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,       # None means N - E0 - I0 - R0 (PRD: S0 = N - 1)
    "E0": 0,
    "I0": 1,
    "R0": 0,          # initial number of recovered individuals
    "days": 160,
    "dt": 1.0,        # time step in days (one Euler update per day by default)
    "epsilon": 0.0,
}


class SEIRModel:
    """Deterministic SEIR model advanced with an explicit Euler time step."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = int(require_positive("N", cfg["N"]))
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.E0 = require_nonnegative("E0", cfg["E0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.initial_recovered = require_nonnegative("R0", cfg["R0"])
        s0 = cfg["S0"]
        if s0 is None:
            s0 = self.N - self.E0 - self.I0 - self.initial_recovered
        self.S0 = require_nonnegative("S0", s0)
        self.epsilon = require_nonnegative("epsilon", cfg["epsilon"])
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        check_population_sum(self.N, {"S0": self.S0, "E0": self.E0,
                                      "I0": self.I0, "R0": self.initial_recovered})
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivative(self, y):
        """Right-hand side of the SEIR equations."""
        susceptible, exposed, infected, _ = y
        pressure = infected + self.epsilon * exposed
        new_infections = self.beta * susceptible * pressure / self.N
        return np.array([
            -new_infections,
            new_infections - self.sigma * exposed,
            self.sigma * exposed - self.gamma * infected,
            self.gamma * infected,
        ])

    def _substep_plan(self):
        """Return (number of Euler sub-steps per day, sub-step length in days)."""
        n_sub = max(1, int(round(1.0 / self.dt)))
        return n_sub, 1.0 / n_sub

    def run_simulation(self) -> dict:
        """Advance from day 0 to ``days`` with explicit Euler steps.

        Returns arrays S, E, I, R, time (day index), and the float
        "R0_basic" (= beta / gamma).
        """
        n_sub, h = self._substep_plan()
        y = np.array([self.S0, self.E0, self.I0, self.initial_recovered], dtype=float)
        out = np.empty((self.days + 1, 4))
        out[0] = y
        for day in range(self.days):
            for _ in range(n_sub):
                y = np.maximum(y + h * self._derivative(y), 0.0)
            out[day + 1] = y
        return {
            "S": out[:, 0].copy(),
            "E": out[:, 1].copy(),
            "I": out[:, 2].copy(),
            "R": out[:, 3].copy(),
            "time": np.arange(self.days + 1),
            "R0_basic": float(self.basic_reproduction_number),
        }
