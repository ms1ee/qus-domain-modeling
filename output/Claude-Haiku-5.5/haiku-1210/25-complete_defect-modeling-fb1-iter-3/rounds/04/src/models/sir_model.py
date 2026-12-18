"""Susceptible-Infectious-Recovered (SIR) model.

Equations (per day):
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
The basic reproduction number is R0 = beta / gamma.
"""

import numpy as np

from models.base import (integrate_rk4, steps_per_day, validate_days,
                         validate_non_negative, validate_population,
                         validate_positive)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,  # initial recovered count (not the reproduction number)
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model integrated with a fourth-order Runge-Kutta scheme."""

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)
        self.N = validate_positive("N", cfg["N"])
        self.I0 = validate_non_negative("I0", cfg["I0"])
        self.R0 = validate_non_negative("R0", cfg["R0"])  # initial recovered
        if "S0" not in user:
            # Susceptibles are whatever remains of the population.
            cfg["S0"] = self.N - self.I0 - self.R0
        self.beta = validate_non_negative("beta", cfg["beta"])
        self.gamma = validate_positive("gamma", cfg["gamma"])
        self.S0 = validate_non_negative("S0", cfg["S0"])
        self.days = validate_days(cfg["days"])
        self.dt = float(cfg["dt"])
        steps_per_day(self.dt)  # validates dt
        validate_population(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})

    def basic_reproduction_number(self):
        """Return the basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def _derivatives(self, y):
        """Right-hand side of the SIR equations for state y = [S, I, R]."""
        s_val, i_val, _ = y
        infection = self.beta * s_val * i_val / self.N
        recovery = self.gamma * i_val
        return np.array([-infection, infection - recovery, recovery], dtype=float)

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with numpy arrays "S", "I", "R", one value per day
        from day 0 to day `days`.
        """
        states = integrate_rk4(self._derivatives,
                               [self.S0, self.I0, self.R0], self.days, self.dt)
        return {
            "S": states[:, 0].copy(),
            "I": states[:, 1].copy(),
            "R": states[:, 2].copy(),
        }
