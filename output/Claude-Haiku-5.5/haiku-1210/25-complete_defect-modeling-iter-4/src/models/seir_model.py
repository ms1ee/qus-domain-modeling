"""Susceptible-Exposed-Infectious-Recovered (SEIR) model (PRD section 2.1)."""

import numpy as np

from models.base import (check_time_grid, integrate_rk4, merge_config,
                         require_non_negative, require_population_balance,
                         require_positive, require_positive_int)

# PRD parameters: beta=0.03, sigma=0.1, gamma=0.1, 160 days, N=10000,
# S0=N-1, E0=0, I0=1, R0=0. "epsilon" is the relative infectiousness of exposed
# individuals (0 = not infectious during the latent period, used in section 2.5).
DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,      # None -> N - E0 - I0 - R0
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "epsilon": 0.0,
}


class SEIRModel:
    """SEIR model with optional infectiousness during the latent period."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.model_name = "SEIR"
        self.N = require_positive_int("N", cfg["N"])
        self.beta = require_positive("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.epsilon = require_non_negative("epsilon", cfg["epsilon"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.initial_recovered = require_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            s0 = self.N - self.E0 - self.I0 - self.initial_recovered
        else:
            s0 = cfg["S0"]
        self.S0 = require_non_negative("S0", s0)
        require_population_balance(self.N, {"S0": self.S0, "E0": self.E0,
                                            "I0": self.I0,
                                            "R0": self.initial_recovered})
        self.days, self.steps_per_day = check_time_grid(cfg["days"], cfg["dt"])
        self.dt = float(cfg["dt"])
        # Basic reproduction number R0 = beta / gamma.
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivatives(self, y):
        """Right-hand side of the SEIR equations."""
        s, e, i, _r = y
        infection = self.beta * s * (i + self.epsilon * e) / self.N
        progression = self.sigma * e
        recovery = self.gamma * i
        return np.array([-infection, infection - progression, progression - recovery, recovery])

    def run_simulation(self):
        """Run the simulation.

        Returns {"S", "E", "I", "R", "time"} arrays (one value per day) and
        "R0_basic", the basic reproduction number beta / gamma.
        """
        initial = np.array([self.S0, self.E0, self.I0, self.initial_recovered], dtype=float)
        trajectory = integrate_rk4(self._derivatives, initial, self.days, self.dt)
        return {
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
