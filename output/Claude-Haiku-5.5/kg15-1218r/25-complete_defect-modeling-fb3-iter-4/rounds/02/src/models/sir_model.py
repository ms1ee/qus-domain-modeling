"""SIR (Susceptible-Infectious-Recovered) epidemic model."""
from __future__ import annotations

import numpy as np

from .common import (check_compartments, check_days, check_dt, check_number,
                     integrate_fixed_step, merge_config)

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1, "R0": 0,
    "days": 100, "dt": 0.1,
}


class SIRModel:
    """SIR model with mass-action-per-capita incidence beta*S*I/N.

    The config key ``R0`` is the initial number of recovered individuals.
    The basic reproduction number (beta/gamma, as specified by the PRD) is
    available through :meth:`basic_reproduction_number`.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_number("N", cfg["N"], minimum=0.0, strict=True)
        self.beta = check_number("beta", cfg["beta"])
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0.0, strict=True)
        self.I0 = check_number("I0", cfg["I0"])
        self.R0 = check_number("R0", cfg["R0"])
        if cfg["S0"] is None:
            cfg["S0"] = self.N - self.I0 - self.R0
        self.S0 = check_number("S0", cfg["S0"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        check_compartments(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})

    def basic_reproduction_number(self) -> float:
        """Return R0 = beta / gamma."""
        return self.beta / self.gamma

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        S, I, _ = y
        infection = self.beta * S * I / self.N
        recovery = self.gamma * I
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays S, I, R (day 0..days)."""
        traj = integrate_fixed_step(self._rhs, [self.S0, self.I0, self.R0],
                                    self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
