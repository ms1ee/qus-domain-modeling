"""Susceptible-Infectious-Recovered (SIR) model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma.
"""

from typing import Dict

import numpy as np

from models.common import check_days, check_number, integrate_ode, merge_config

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


def sir_rhs(t, y, N, beta, gamma):
    """Right-hand side of the SIR ODE system."""
    susceptible, infectious, _recovered = y
    new_infections = beta * susceptible * infectious / N
    recoveries = gamma * infectious
    return [-new_infections, new_infections - recoveries, recoveries]


class SIRModel:
    """SIR model. The config key R0 is the initial recovered count."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0, strict=True)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        self.initial_recovered = check_number("R0", cfg["R0"], minimum=0)
        initial_s = cfg["S0"]
        if initial_s is None:
            initial_s = self.N - self.I0 - self.initial_recovered
        self.S0 = check_number("S0", initial_s, minimum=0)
        self.days, self.dt = check_days(cfg["days"], cfg["dt"])
        if self.S0 + self.I0 + self.initial_recovered > self.N + 1e-9:
            raise ValueError("S0 + I0 + R0 must not exceed N")
        self.basic_reproduction_number = self.beta / self.gamma

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Integrate the model and return the S, I and R series."""
        trajectory = integrate_ode(
            sir_rhs, [self.S0, self.I0, self.initial_recovered], self.days, self.dt,
            args=(self.N, self.beta, self.gamma))
        return {
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
