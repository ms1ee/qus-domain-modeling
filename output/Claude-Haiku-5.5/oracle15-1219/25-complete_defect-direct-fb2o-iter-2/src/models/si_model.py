"""Susceptible-Infectious (SI) model.

Equations (N = S + I):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from numerics import normalize_time_settings, require_number, rk4_integrate

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """Deterministic SI model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: optional dict with keys N, beta, r, S0, I0, days, dt.
                Missing keys take the values in ``DEFAULT_CONFIG``.

        Raises:
            ValueError: if a parameter is invalid.
        """
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.N = require_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = require_number("beta", cfg["beta"], minimum=0)
        self.r = require_number("r", cfg["r"], minimum=0)
        self.S0 = require_number("S0", cfg["S0"], minimum=0)
        self.I0 = require_number("I0", cfg["I0"], minimum=0)
        self.days, self.steps_per_day = normalize_time_settings(cfg["days"], cfg["dt"])
        self.dt = float(cfg["dt"])
        if abs(self.S0 + self.I0 - self.N) > 1e-6 * self.N:
            raise ValueError("S0 + I0 must equal N for the SI model")

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict: "time" (days 0..days), "S" and "I" numpy arrays with one value per day.
        """
        def derivative(y):
            s, i = y
            new_infections = self.beta * self.r * s * i / self.N
            return np.array([-new_infections, new_infections])

        trajectory = rk4_integrate(derivative, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": trajectory[:, 0],
            "I": trajectory[:, 1],
        }
