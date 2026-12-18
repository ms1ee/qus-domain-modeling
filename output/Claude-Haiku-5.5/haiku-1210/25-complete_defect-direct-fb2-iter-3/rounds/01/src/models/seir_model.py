"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

The system is advanced with the standard forward-Euler update. Each simulated
day is split into sub-steps of length ``dt``. An optional
``latent_infectiousness`` factor lets exposed (incubation period) individuals
transmit the disease with a fraction of the infectious rate. The default of
0.0 reproduces the standard non-infectious latent period.
"""

import numpy as np

from validation import (check_population_sum, require_non_negative,
                        require_positive, require_positive_int)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR epidemic model integrated with a forward-Euler scheme."""

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.latent_infectiousness = require_non_negative(
            "latent_infectiousness", cfg["latent_infectiousness"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        if "S0" in user:
            self.S0 = require_non_negative("S0", user["S0"])
        else:
            self.S0 = require_non_negative(
                "S0", self.N - self.E0 - self.I0 - self.R0)
        check_population_sum(self.N, {"S0": self.S0, "E0": self.E0,
                                      "I0": self.I0, "R0": self.R0})
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.R0_basic = float(self.beta / self.gamma)

    def _rhs(self, y):
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        force = self.beta * (i + self.latent_infectiousness * e) * s / self.N
        return np.array([
            -force,
            force - self.sigma * e,
            self.sigma * e - self.gamma * i,
            self.gamma * i,
        ])

    def _euler_days(self):
        """Forward-Euler integration returning one state row per day."""
        steps = max(1, int(round(1.0 / min(self.dt, 1.0))))
        h = 1.0 / steps
        y = np.array([self.S0, self.E0, self.I0, self.R0], dtype=float)
        out = np.empty((self.days + 1, 4))
        out[0] = y
        for day in range(1, self.days + 1):
            for _ in range(steps):
                y = y + h * self._rhs(y)
                y = np.maximum(y, 0.0)
            out[day] = y
        return out

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays "S", "E", "I", "R", "time" (day index) and
        the float "R0_basic" (beta / gamma).
        """
        y = self._euler_days()
        return {
            "S": y[:, 0].copy(),
            "E": y[:, 1].copy(),
            "I": y[:, 2].copy(),
            "R": y[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": self.R0_basic,
        }
