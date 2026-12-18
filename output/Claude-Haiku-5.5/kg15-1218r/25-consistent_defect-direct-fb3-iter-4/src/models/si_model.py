"""Susceptible-Infectious (SI) model.

Equations (N = total population, r = contact rate, beta = transmission rate):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from .integrators import rk4_integrate
from .validation import (check_non_negative, check_population,
                         check_time_settings, merge_config, raise_on_errors)

MODEL_NAME = "SI model"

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
    """Return a list of parameter error messages (empty when valid)."""
    errors = []
    check_non_negative("beta", cfg["beta"], errors)
    check_non_negative("r", cfg["r"], errors)
    check_population(cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"]}, errors)
    check_time_settings(cfg["days"], cfg["dt"], errors)
    return errors


class SIModel:
    """SI epidemic model integrated with RK4 and sampled once per day."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        raise_on_errors(MODEL_NAME, validate_si_config(cfg))
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])

    def _current_config(self):
        """Return the present attribute values as a configuration dict."""
        return {"N": self.N, "beta": self.beta, "r": self.r, "S0": self.S0,
                "I0": self.I0, "days": self.days, "dt": self.dt}

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with numpy arrays "time", "S" and "I" (one value per
        day from day 0 to day ``days``).
        """
        raise_on_errors(MODEL_NAME, validate_si_config(self._current_config()))
        N, beta, r = float(self.N), float(self.beta), float(self.r)

        def deriv(t, y):
            s, i = y
            new_cases = beta * r * s * i / N
            return np.array([-new_cases, new_cases])

        data = rk4_integrate(deriv, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": data[:, 0],
            "I": data[:, 1],
        }
