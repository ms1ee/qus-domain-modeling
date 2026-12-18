"""SIR (Susceptible-Infectious-Recovered) epidemic model."""

import numpy as np

from models.base import (check_days, check_dt, check_number,
                         check_population, integrate_daily, merge_config)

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
    """Deterministic SIR model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0, strict=True)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        self.initial_recovered = check_number("R0", cfg["R0"], minimum=0)
        if cfg["S0"] is None:
            s0 = self.N - self.I0 - self.initial_recovered
        else:
            s0 = cfg["S0"]
        self.S0 = check_number("S0", s0, minimum=0)
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        check_population(
            self.N,
            {"S0": self.S0, "I0": self.I0, "R0": self.initial_recovered},
            exact=False,
        )
        self.S = None
        self.I = None
        self.R = None

    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def _rhs(self, y):
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Run the simulation; returns S, I, R arrays plus time and R0_basic."""
        y0 = [self.S0, self.I0, self.initial_recovered]
        traj = integrate_daily(self._rhs, y0, self.days, self.dt)
        self.S = traj[:, 0].copy()
        self.I = traj[:, 1].copy()
        self.R = traj[:, 2].copy()
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": self.S,
            "I": self.I,
            "R": self.R,
            "R0_basic": self.basic_reproduction_number(),
        }
