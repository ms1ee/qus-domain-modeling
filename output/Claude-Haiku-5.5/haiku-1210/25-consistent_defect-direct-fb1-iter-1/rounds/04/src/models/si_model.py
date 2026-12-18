"""Classic Susceptible-Infectious (SI) model.

Equations (N = S + I constant):
    dS/dt = -r * beta * S * I / N
    dI/dt = +r * beta * S * I / N
"""

import numpy as np

from models.base import (integrate, raise_on_errors, validate_initial,
                         validate_population, validate_rate, validate_time)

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
    """Return a list of error messages for an SI configuration."""
    errors = []
    errors += validate_population(cfg["N"])
    errors += validate_rate("beta", cfg["beta"])
    errors += validate_rate("r", cfg["r"])
    errors += validate_time(cfg["days"], cfg["dt"])
    errors += validate_initial(cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"]})
    return errors


class SIModel:
    """Deterministic SI model integrated with RK4."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        raise_on_errors(validate_si_config(cfg))
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            "time" (day index), "S" and "I" numpy arrays with one value per day
            from day 0 to day ``days``.
        """
        def deriv(y):
            S, I = y
            infection = self.r * self.beta * S * I / self.N
            return np.array([-infection, infection])

        out = integrate(deriv, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": out[:, 0],
            "I": out[:, 1],
        }
