"""SEIR (Susceptible-Exposed-Infectious-Recovered) model."""

import numpy as np

from models.base import CompartmentalModel, integrate_daily, merge_config
from validation import require_non_negative, require_positive, require_positive_int

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 1.0,
    "infectious_in_incubation": False,
}


class SEIRModel(CompartmentalModel):
    """SEIR model with contact-based force of infection beta * r * (I + [E]) * S / N.

    Attributes:
        N: total population.
        beta: transmission probability per contact.
        r: contact rate.
        sigma: incubation-to-infection rate.
        gamma: recovery rate.
        infectious_in_incubation: whether exposed individuals transmit.
        basic_reproduction_number: beta * r / gamma.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        days = require_positive_int("days", cfg["days"])
        dt = require_positive("dt", cfg["dt"])
        super().__init__("SEIR", "SEIR", dt, days)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.r = require_non_negative("r", cfg["r"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        s0 = cfg["S0"]
        if s0 is None:
            s0 = self.N - self.E0 - self.I0 - self.R0
        self.S0 = require_non_negative("S0", s0)
        if self.S0 + self.E0 + self.I0 + self.R0 > self.N + 1e-9:
            raise ValueError("initial compartments must not exceed N")
        self.infectious_in_incubation = bool(cfg["infectious_in_incubation"])
        self.dt = dt
        self.days = days
        self.basic_reproduction_number = self.beta * self.r / self.gamma

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with "S", "E", "I", "R", "time" arrays and "R0_basic" float.
        """
        contact_coefficient = self.beta * self.r / self.N
        infect_weight = 1.0 if self.infectious_in_incubation else 0.0
        sigma, gamma = self.sigma, self.gamma

        def rhs(y):
            s, e, i, _ = y
            force = contact_coefficient * s * (i + infect_weight * e)
            return np.array([-force,
                             force - sigma * e,
                             sigma * e - gamma * i,
                             gamma * i])

        out = integrate_daily(rhs, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt)
        return {
            "S": out[:, 0].copy(),
            "E": out[:, 1].copy(),
            "I": out[:, 2].copy(),
            "R": out[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
