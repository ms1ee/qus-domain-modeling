"""Susceptible-Infectious-Recovered (SIR) model (PRD section 2.1)."""

import numpy as np

from models.base import (check_time_grid, integrate_rk4, merge_config,
                         require_non_negative, require_population_balance,
                         require_positive, require_positive_int)

# PRD parameters: beta=0.05, gamma=0.1, 100 days. S0 defaults to N - I0 - R0.
DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,          # initial number of recovered individuals (not R0 = beta/gamma)
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR model: dS = -beta*S*I/N, dI = beta*S*I/N - gamma*I, dR = gamma*I."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.model_name = "SIR"
        self.N = require_positive_int("N", cfg["N"])
        self.beta = require_positive("beta", cfg["beta"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.initial_recovered = require_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            s0 = self.N - self.I0 - self.initial_recovered
        else:
            s0 = cfg["S0"]
        self.S0 = require_non_negative("S0", s0)
        require_population_balance(self.N, {"S0": self.S0, "I0": self.I0,
                                            "R0": self.initial_recovered})
        self.days, self.steps_per_day = check_time_grid(cfg["days"], cfg["dt"])
        self.dt = float(cfg["dt"])
        # Basic reproduction number R0 = beta / gamma.
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivatives(self, y):
        """Right-hand side of the SIR equations."""
        s, i, _r = y
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation and return {"S", "I", "R"} arrays, one value per day."""
        initial = np.array([self.S0, self.I0, self.initial_recovered], dtype=float)
        trajectory = integrate_rk4(self._derivatives, initial, self.days, self.dt)
        return {
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
