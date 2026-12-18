"""Susceptible-Infectious (SI) model with contact rate r."""

from __future__ import annotations

import numpy as np

from config import SI_DEFAULTS, merge_config
from models.integrator import integrate_rk4
from validation import (check_days, check_non_negative, check_positive,
                        check_time_step, resolve_susceptible)


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N.

    Configuration keys: N, beta, r, S0, I0, days, dt. ``S0`` may be None, in which
    case it is derived as ``N - I0``.
    """

    def __init__(self, config=None):
        cfg = merge_config(SI_DEFAULTS, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.r = check_non_negative("r", cfg["r"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.S0 = resolve_susceptible(self.N, cfg["S0"], {"I0": self.I0})
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        s, i = y
        infection = self.beta * self.r * s * i / self.N
        return np.array([-infection, infection])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns
        -------
        dict
            ``"S"`` and ``"I"`` numpy arrays with one value per day from day 0 to ``days``.
        """
        traj = integrate_rk4(self._derivatives, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
