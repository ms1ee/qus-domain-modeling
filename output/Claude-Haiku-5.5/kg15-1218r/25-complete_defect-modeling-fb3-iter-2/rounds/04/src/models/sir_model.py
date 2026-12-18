"""Susceptible-Infectious-Recovered (SIR) model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt = beta * S * I / N - gamma * I
    dR/dt = gamma * I

The basic reproduction number is R0 = beta / gamma.
"""

import numpy as np

from models.base import Model, integrate_ode, resolve_susceptible
from validation import check_compartments, check_number, to_positive_int

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1.0,
    "R0": 0.0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel(Model):
    """SIR epidemic model.

    The config key ``R0`` denotes the initial number of recovered individuals.
    The basic reproduction number is exposed as ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        days = to_positive_int(cfg["days"], "days")
        super().__init__("SIR", days, cfg["dt"])
        self.N = check_number("N", cfg["N"], 0.0, strict_minimum=True)
        self.beta = check_number("beta", cfg["beta"], 0.0)
        self.gamma = check_number("gamma", cfg["gamma"], 0.0, strict_minimum=True)
        self.I0 = check_number("I0", cfg["I0"], 0.0)
        self.R0_initial = check_number("R0", cfg["R0"], 0.0)
        self.S0 = resolve_susceptible(
            self.N, cfg["S0"], {"I": self.I0, "R": self.R0_initial}
        )
        check_compartments(
            self.N, {"S": self.S0, "I": self.I0, "R": self.R0_initial}
        )
        self.dt = self.timeStep
        self.basic_reproduction_number = self.beta / self.gamma

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with keys "S", "I", "R": arrays with one value per day (day 0..days).
        """

        def deriv(_t, y):
            s, i, _r = y
            new_infections = self.beta * s * i / self.N
            return np.array([-new_infections, new_infections - self.gamma * i, self.gamma * i])

        out = integrate_ode(
            deriv, [self.S0, self.I0, self.R0_initial], self.simulationDays, self.dt
        )
        out = np.clip(out, 0.0, None)
        return {"S": out[:, 0], "I": out[:, 1], "R": out[:, 2]}
