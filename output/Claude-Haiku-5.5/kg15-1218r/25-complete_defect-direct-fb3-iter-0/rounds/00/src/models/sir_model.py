"""Deterministic SIR (Susceptible-Infectious-Recovered) model."""

import numpy as np

from models.common import (check_population, get_count, get_number,
                           merge_config, resolve_susceptible)
from models.integrators import integrate_daily, steps_per_day

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,   # None -> N - I0 - R0
    "I0": 1,
    "R0": 0,      # initial number of recovered individuals
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model with mass-action transmission beta*S*I/N and recovery gamma*I."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = get_number(cfg, "N", positive=True)
        self.beta = get_number(cfg, "beta")
        self.gamma = get_number(cfg, "gamma", positive=True)
        self.I0 = get_number(cfg, "I0")
        # Initial recovered count (not the reproduction number).
        self.R0 = get_number(cfg, "R0")
        self.S0 = resolve_susceptible(cfg, self.N, ["I0", "R0"])
        self.days = get_count(cfg, "days", minimum=1)
        self.dt = get_number(cfg, "dt", positive=True)
        steps_per_day(self.dt)
        check_population(self.N, {"S": self.S0, "I": self.I0, "R": self.R0})

    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def _rhs(self, y):
        """Right-hand side of the SIR equations."""
        s, i, r = y
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Run the simulation and return daily S, I, R arrays (day 0..days)."""
        traj = integrate_daily(self._rhs, [self.S0, self.I0, self.R0],
                               self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
