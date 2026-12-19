"""SI (Susceptible-Infectious) epidemic model."""

import numpy as np

from models.base_model import Model
from models.numerics import check_number, check_time_settings, rk4_integrate

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel(Model):
    """SI model with contact-based transmission.

    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.r = check_number("r", cfg["r"], minimum=0)
        self.S0 = check_number("S0", cfg["S0"], minimum=0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        if self.S0 + self.I0 > self.N * (1.0 + 1e-9):
            raise ValueError(f"S0 + I0 ({self.S0 + self.I0}) exceeds N ({self.N})")
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        super().__init__("SI", self.N, self.days)

    def _derivative(self, y):
        """Right-hand side of the SI equations."""
        s, i = y
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Integrate the model and return {"S": array, "I": array}, one value per day 0..days."""
        traj = rk4_integrate(self._derivative, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0], "I": traj[:, 1]}
