"""Susceptible-Infectious-Recovered (SIR) model."""

from __future__ import annotations

import numpy as np

from .numerics import (check_days, check_number, check_total, merge_config,
                       rk4_integrate)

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
    """SIR model with mass-action contacts.

    dS/dt = -beta*S*I/N,  dI/dt = beta*S*I/N - gamma*I,  dR/dt = gamma*I

    The config key ``R0`` is the initial number of recovered individuals; the
    basic reproduction number beta/gamma is exposed as
    ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_number("N", cfg["N"], 0.0, strict=True)
        self.beta = check_number("beta (transmission rate)", cfg["beta"], 0.0)
        self.gamma = check_number("gamma (recovery rate)", cfg["gamma"], 0.0,
                                  strict=True)
        self.S0 = check_number("S0", cfg["S0"], 0.0)
        self.I0 = check_number("I0", cfg["I0"], 0.0)
        self.initial_recovered = check_number("R0 (initial recovered)",
                                              cfg["R0"], 0.0)
        self.days = check_days(cfg["days"])
        self.dt = check_number("dt", cfg["dt"], 0.0, strict=True)
        check_total(self.N, {"S0": self.S0, "I0": self.I0,
                             "R0": self.initial_recovered})
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivatives(self, state: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        s, i, _ = state
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections, new_infections - recoveries,
                         recoveries])

    def run_simulation(self) -> dict:
        """Simulate the model.

        Returns:
            dict with keys "S", "I", "R" as numpy arrays (day 0..days).
        """
        states = rk4_integrate(
            self._derivatives,
            [self.S0, self.I0, self.initial_recovered],
            self.days, self.dt)
        return {"S": states[:, 0], "I": states[:, 1], "R": states[:, 2]}
