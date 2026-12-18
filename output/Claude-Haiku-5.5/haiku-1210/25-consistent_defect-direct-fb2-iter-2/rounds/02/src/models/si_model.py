"""Susceptible-Infectious (SI) model."""

import numpy as np

from models.numerics import integrate, validate_time_grid
from models.validation import check_model_config

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
    "days": 200, "dt": 0.1,
}


class SIModel:
    """
    SI model with force of infection beta * r * S * I / N.

    dS/dt = -beta*r*S*I/N,  dI/dt = beta*r*S*I/N
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        errors = check_model_config(cfg, ("beta", "r"), ("S0", "I0"))
        if errors:
            raise ValueError("Invalid SI model parameters: " + "; ".join(errors))
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        validate_time_grid(self.days, self.dt)

    def run_simulation(self):
        """Integrate the SI system and return daily S and I arrays (day 0..days)."""
        coeff = self.beta * self.r / self.N

        def rhs(y):
            new_cases = coeff * y[0] * y[1]
            return np.array([-new_cases, new_cases])

        result = integrate(rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "S": result[:, 0],
            "I": result[:, 1],
            "time": np.arange(self.days + 1),
        }
