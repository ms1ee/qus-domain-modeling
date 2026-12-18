"""Susceptible-Infectious (SI) model.

Equations (contact-based mass action):
    new infections per day = beta * r * S * I / N
    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
"""

import numpy as np

from numerics import simulate_daily
from validation import check_nonnegative, check_population, check_timing, raise_if_errors

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


def validate_si_config(cfg):
    """Return a list of parameter errors for the SI model configuration."""
    errors = check_population(cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"]})
    errors += check_nonnegative("beta", cfg["beta"])
    errors += check_nonnegative("r", cfg["r"])
    errors += check_timing(cfg["days"], cfg["dt"])
    return errors


class SIModel:
    """SI epidemic model integrated with an RK4 scheme."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        raise_if_errors(validate_si_config(cfg), "SI")
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.days = int(round(cfg["days"]))
        self.dt = float(cfg["dt"])

    def _rhs(self, y):
        """Right-hand side of the SI equations."""
        S, I = y
        new_infections = self.beta * self.r * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            "time": day numbers 0..days; "S" and "I": state per day.
        """
        daily = simulate_daily(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": daily[:, 0].copy(),
            "I": daily[:, 1].copy(),
        }
