"""Susceptible-Infectious-Recovered (SIR) epidemic model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta / gamma.
"""

from __future__ import annotations

import numpy as np

from models.base import (
    EpidemicModel,
    check_closed_population,
    check_non_negative,
    check_positive,
    merge_config,
    rk4_integrate,
)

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


class SIRModel(EpidemicModel):
    """SIR model.

    Config keys: N, beta, gamma, S0, I0, R0 (initial recovered count), days, dt.
    Attributes:
        beta, gamma: transmission and recovery rates.
        initial_recovered: initial recovered count (config key R0).
        basic_reproduction_number: beta / gamma.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        super().__init__("SIR", cfg["N"], cfg["days"], cfg["dt"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.initial_recovered = check_non_negative("R0", cfg["R0"])
        check_closed_population(
            self.S0 + self.I0 + self.initial_recovered, self.N, "SIR model"
        )
        self.basic_reproduction_number = self.beta / self.gamma

    def derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations for state [S, I, R]."""
        susceptible, infected, _recovered = y
        new_infections = self.beta * susceptible * infected / self.N
        recoveries = self.gamma * infected
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns:
            dict with keys "S", "I", "R": arrays with one value per day
            from day 0 to day ``days`` inclusive.
        """
        initial = [self.S0, self.I0, self.initial_recovered]
        trajectory = rk4_integrate(self.derivatives, initial, self.days,
                                   self.steps_per_day)
        return {
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
