"""Susceptible-Infectious (SI) model.

Equations (contact-based transmission):
    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
"""

import numpy as np

from models.base import Model, integrate_ode, resolve_susceptible
from validation import check_compartments, check_number, to_positive_int

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": None,
    "I0": 1.0,
    "days": 200,
    "dt": 0.1,
}


class SIModel(Model):
    """SI epidemic model simulated with RK4 integration."""

    def __init__(self, config=None):
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        days = to_positive_int(cfg["days"], "days")
        super().__init__("SI", days, cfg["dt"])
        self.N = check_number("N", cfg["N"], 0.0, strict_minimum=True)
        self.beta = check_number("beta", cfg["beta"], 0.0)
        self.r = check_number("r", cfg["r"], 0.0)
        self.I0 = check_number("I0", cfg["I0"], 0.0)
        self.S0 = resolve_susceptible(self.N, cfg["S0"], {"I": self.I0})
        check_compartments(self.N, {"S": self.S0, "I": self.I0})
        self.dt = self.timeStep

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with keys "S" and "I": arrays with one value per day (day 0..days).
        """
        contact = self.beta * self.r

        def deriv(_t, y):
            s, i = y
            new_infections = contact * s * i / self.N
            return np.array([-new_infections, new_infections])

        out = integrate_ode(deriv, [self.S0, self.I0], self.simulationDays, self.dt)
        out = np.clip(out, 0.0, None)
        return {"S": out[:, 0], "I": out[:, 1]}
