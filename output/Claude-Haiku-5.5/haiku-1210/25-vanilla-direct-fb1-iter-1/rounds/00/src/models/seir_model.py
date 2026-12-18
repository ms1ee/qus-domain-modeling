"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

from __future__ import annotations

import numpy as np

from models.base import (check_initial_conditions, integrate_rk4, merge_config,
                         require_nonnegative, require_positive, validate_time_parameters)

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
    "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model with contact rate r.

    Infection force: beta*r*S*(I + k*E)/N, where k = latent_infectiousness
    (k = 0 means exposed individuals are not infectious).
    The basic reproduction number is R0 = beta*r*(k/sigma + 1/gamma).
    When config is None, N=10000, S0=N-1, E0=0, I0=1, R0=0 are used.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.r = require_nonnegative("r", cfg["r"])
        self.latent_infectiousness = require_nonnegative(
            "latent_infectiousness", cfg["latent_infectiousness"])
        self.E0 = require_nonnegative("E0", cfg["E0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.R0_init = require_nonnegative("R0", cfg["R0"])
        if cfg["S0"] is None:
            s0_value = self.N - self.E0 - self.I0 - self.R0_init
        else:
            s0_value = cfg["S0"]
        self.S0 = require_nonnegative("S0", s0_value)
        self.days, self.dt = validate_time_parameters(cfg["days"], cfg["dt"])
        check_initial_conditions(self.N, {"S0": self.S0, "E0": self.E0,
                                          "I0": self.I0, "R0": self.R0_init})

    @property
    def basic_reproduction_number(self) -> float:
        """Basic reproduction number R0 = beta*r*(k/sigma + 1/gamma)."""
        return self.beta * self.r * (self.latent_infectiousness / self.sigma + 1.0 / self.gamma)

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        S, E, I, _ = y
        infection = self.beta * self.r * S * (I + self.latent_infectiousness * E) / self.N
        progression = self.sigma * E
        recovery = self.gamma * I
        return np.array([-infection, infection - progression, progression - recovery, recovery])

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays S, E, I, R, time and R0_basic."""
        y0 = np.array([self.S0, self.E0, self.I0, self.R0_init], dtype=float)
        traj = integrate_rk4(self._rhs, y0, self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "R0_basic": float(self.basic_reproduction_number),
        }
