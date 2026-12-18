"""Susceptible-Infectious (SI) model.

Equations (per day):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

from models.base import (integrate_rk4, steps_per_day, validate_days,
                         validate_non_negative, validate_population,
                         validate_positive)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI model integrated with a fourth-order Runge-Kutta scheme."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = validate_positive("N", cfg["N"])
        self.beta = validate_non_negative("beta", cfg["beta"])
        self.r = validate_non_negative("r", cfg["r"])
        self.S0 = validate_non_negative("S0", cfg["S0"])
        self.I0 = validate_non_negative("I0", cfg["I0"])
        self.days = validate_days(cfg["days"])
        self.dt = float(cfg["dt"])
        steps_per_day(self.dt)  # validates dt
        validate_population(self.N, {"S0": self.S0, "I0": self.I0})

    def _derivatives(self, y):
        """Right-hand side of the SI equations for state y = [S, I]."""
        s_val, i_val = y
        new_infections = self.beta * self.r * s_val * i_val / self.N
        return _as_array(-new_infections, new_infections)

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with numpy arrays "S" and "I", one value per day
        from day 0 to day `days`.
        """
        states = integrate_rk4(self._derivatives, [self.S0, self.I0], self.days, self.dt)
        return {"S": states[:, 0].copy(), "I": states[:, 1].copy()}


def _as_array(first, second):
    """Build a two-element numpy array (kept separate for clarity)."""
    import numpy as np
    return np.array([first, second], dtype=float)
