"""Susceptible-Infectious-Recovered (SIR) model.

dS/dt = -beta * S * I / N
dI/dt =  beta * S * I / N - gamma * I
dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma.
"""

import numpy as np

from .common import (require_days, require_nonnegative, require_population_sum,
                     require_positive, require_time_step, rk4_daily)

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
    """SIR epidemic model.

    The config key R0 is the initial number of recovered individuals.
    The basic reproduction number is stored in basic_reproduction_number.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta (transmission rate)", cfg["beta"])
        gamma = cfg["gamma"]
        try:
            gamma_value = float(gamma)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"gamma must be a number, got {gamma!r}") from exc
        if gamma_value == 0:
            raise ValueError("recovery rate gamma must be positive; "
                             "a zero recovery rate gives an undefined R0")
        self.gamma = require_positive("gamma (recovery rate)", gamma_value)
        self.S0 = require_nonnegative("S0", cfg["S0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.R0 = require_nonnegative("R0 (initial recovered)", cfg["R0"])
        require_population_sum(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma
        self.S = None
        self.I = None
        self.R = None

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self) -> dict:
        """Run the simulation and return daily S, I and R arrays."""
        traj = rk4_daily(self._derivatives, [self.S0, self.I0, self.R0],
                         self.days, self.dt)
        self.S = traj[:, 0].copy()
        self.I = traj[:, 1].copy()
        self.R = traj[:, 2].copy()
        return {"S": self.S, "I": self.I, "R": self.R,
                "time": np.arange(self.days + 1)}
