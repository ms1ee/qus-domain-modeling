"""Susceptible-Infectious-Recovered (SIR) compartmental model."""

from __future__ import annotations

import numpy as np

from config import SIR_DEFAULTS, merge_config
from models.integrator import integrate_rk4
from validation import (check_days, check_non_negative, check_positive,
                        check_time_step, resolve_susceptible)


class SIRModel:
    """SIR model.

    dS/dt = -beta*S*I/N,  dI/dt = beta*S*I/N - gamma*I,  dR/dt = gamma*I.

    Configuration keys: N, beta, gamma, S0, I0, R0, days, dt. ``R0`` is the initial
    number of recovered individuals (not the reproduction number); ``S0`` may be None.
    """

    def __init__(self, config=None):
        cfg = merge_config(SIR_DEFAULTS, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.initial_recovered = check_non_negative("R0", cfg["R0"])
        self.S0 = resolve_susceptible(
            self.N, cfg["S0"], {"I0": self.I0, "R0": self.initial_recovered})
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])

    def basic_reproduction_number(self) -> float:
        """Basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        new_infections = self.beta * s * i / self.N
        return np.array([-new_infections,
                         new_infections - self.gamma * i,
                         self.gamma * i])

    def run_simulation(self) -> dict:
        """Run the simulation and return ``S``, ``I``, ``R`` arrays (day 0 to ``days``)."""
        y0 = [self.S0, self.I0, self.initial_recovered]
        traj = integrate_rk4(self._derivatives, y0, self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy(), "R": traj[:, 2].copy()}
