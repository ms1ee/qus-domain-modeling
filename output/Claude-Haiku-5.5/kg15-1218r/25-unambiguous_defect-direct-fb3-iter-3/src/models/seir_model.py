"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model.

Equations (contact rate r, transmission probability beta, incubation-to-infection
rate sigma, recovery rate gamma):
    force = beta * r * (I + eps * E) / N        # eps = latent_infectiousness
    dS/dt = -force * S
    dE/dt =  force * S - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta * r * (eps / sigma + 1 / gamma).
With eps = 0 (no infectiousness during the latent period) this is beta * r / gamma.
"""

import numpy as np

from models.integrator import integrate_rk4
from validators import (
    check_time_step,
    require_non_negative,
    require_positive,
    require_positive_int,
    require_probability,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 1.0,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """Deterministic SEIR model with optional infectiousness during incubation."""

    def __init__(self, config=None):
        user = dict(config or {})
        self.config = dict(DEFAULT_CONFIG)
        self.config.update(user)
        cfg = self.config
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.latent_infectiousness = require_probability(
            "latent_infectiousness", cfg["latent_infectiousness"]
        )
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        if user.get("S0") is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = require_non_negative("S0", user["S0"])
        self.days = require_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        if self.S0 + self.E0 + self.I0 + self.R0 > self.N * (1 + 1e-9):
            raise ValueError("initial compartments must not exceed the total population N")

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number including latent-period infectiousness."""
        return self.beta * self.r * (
            self.latent_infectiousness / self.sigma + 1.0 / self.gamma
        )

    def run_simulation(self):
        """Integrate the model and return daily S, E, I, R trajectories."""
        beta_r = self.beta * self.r
        eps = self.latent_infectiousness
        sigma, gamma, population = self.sigma, self.gamma, self.N

        def rhs(y):
            force = beta_r * (y[2] + eps * y[1]) / population
            new_exposed = force * y[0]
            return np.array([
                -new_exposed,
                new_exposed - sigma * y[1],
                sigma * y[1] - gamma * y[2],
                gamma * y[2],
            ])

        traj = integrate_rk4(
            rhs, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "R0_basic": float(self.basic_reproduction_number),
        }
