"""Susceptible-Infectious (SI) model.

Mean-field equations with contact rate r:
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

from typing import Dict

import numpy as np

from models.common import check_days, check_number, integrate_ode, merge_config

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


def si_rhs(t, y, N, beta, r):
    """Right-hand side of the SI ODE system."""
    susceptible, infectious = y
    new_infections = beta * r * susceptible * infectious / N
    return [-new_infections, new_infections]


class SIModel:
    """Susceptible-Infectious model driven by transmission rate and contact rate."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.r = check_number("r", cfg["r"], minimum=0)
        self.S0 = check_number("S0", cfg["S0"], minimum=0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        self.days, self.dt = check_days(cfg["days"], cfg["dt"])
        if self.S0 + self.I0 > self.N + 1e-9:
            raise ValueError("S0 + I0 must not exceed N")

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Integrate the model and return the S and I series (days 0..days)."""
        trajectory = integrate_ode(si_rhs, [self.S0, self.I0], self.days, self.dt,
                                   args=(self.N, self.beta, self.r))
        return {"S": trajectory[:, 0].copy(), "I": trajectory[:, 1].copy()}
