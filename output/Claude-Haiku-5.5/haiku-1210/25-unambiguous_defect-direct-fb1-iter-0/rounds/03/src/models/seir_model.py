"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

    dS/dt = -beta * r * S * (I + eps * E) / N
    dE/dt =  beta * r * S * (I + eps * E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``eps`` (config key ``exposed_infectiousness``) is the relative infectiousness
of exposed individuals during the incubation period; it is 0 in the standard
model and positive for the latent-period comparison.
"""

from __future__ import annotations

import logging

import numpy as np

from models.common import integrate_ode, merge_config
from validation import (check_number, check_population,
                        check_positive_int, check_result_consistency)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,          # None -> N - E0 - I0 - R0
    "E0": 0,
    "I0": 1,
    "R0": 0,             # initial recovered count
    "days": 180,
    "dt": 1.0,
    "exposed_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR epidemic model with optional infectiousness during incubation."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_number("N", cfg["N"], minimum=0, strict_min=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.sigma = check_number("sigma", cfg["sigma"], minimum=0,
                                  strict_min=True)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0,
                                  strict_min=True)
        self.r = check_number("r", cfg["r"], minimum=0)
        self.E0 = check_number("E0", cfg["E0"], minimum=0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        self.R0 = check_number("R0", cfg["R0"], minimum=0)
        s0 = cfg["S0"]
        if s0 is None:
            s0 = self.N - self.E0 - self.I0 - self.R0
        self.S0 = check_number("S0", s0, minimum=0)
        self.exposed_infectiousness = check_number(
            "exposed_infectiousness", cfg["exposed_infectiousness"],
            minimum=0)
        self.days = check_positive_int("days", cfg["days"])
        self.dt = check_number("dt", cfg["dt"], minimum=0, strict_min=True)
        check_population(self.N, {"S0": self.S0, "E0": self.E0,
                                  "I0": self.I0, "R0": self.R0})
        # Next-generation estimate of R0 (S0/N is taken as 1).
        self.R0_basic = self.beta * self.r * (
            1.0 / self.gamma + self.exposed_infectiousness / self.sigma)

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays "S", "E", "I", "R", "time", and the float
        "R0_basic".
        """
        beta, r_contact, sigma, gamma = self.beta, self.r, self.sigma, \
            self.gamma
        eps, n_total = self.exposed_infectiousness, self.N

        def rhs(y):
            s, e, i = y[0], y[1], y[2]
            new = beta * r_contact * s * (i + eps * e) / n_total
            return np.array([-new,
                             new - sigma * e,
                             sigma * e - gamma * i,
                             gamma * i])

        traj = integrate_ode(rhs, [self.S0, self.E0, self.I0, self.R0],
                             self.days, self.dt)
        result = {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.R0_basic),
        }
        check_result_consistency(result, compartments=("S", "E", "I", "R"),
                                 total=self.N)
        return result
