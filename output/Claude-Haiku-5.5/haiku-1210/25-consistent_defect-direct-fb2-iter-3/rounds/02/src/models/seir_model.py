"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

    dS/dt = -beta * r * S * (I + k * E) / N
    dE/dt =  beta * r * S * (I + k * E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

k (config key ``latent_transmission``) is the relative infectiousness of
exposed individuals during the incubation period; k = 0 is the standard model.
"""

import logging
import math

import numpy as np

from models.integrator import rk4_integrate
from models.validation import (
    check_initial_conditions,
    check_non_negative,
    check_population,
    check_range,
    check_time_parameters,
    to_finite_float,
)

logger = logging.getLogger(__name__)

_DEFAULTS = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_transmission": 0.0,
}


class SEIRModel:
    """Deterministic SEIR model.

    Config keys: N, beta, sigma, gamma, r, S0, E0, I0, R0 (initial recovered),
    days, dt, latent_transmission. ``config=None`` uses the PRD parameters.
    """

    def __init__(self, config=None):
        cfg = {**_DEFAULTS, **(config or {})}
        self.N = check_population(cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.r = check_non_negative("r", cfg["r"])
        self.latent_transmission = check_range(
            "latent_transmission", cfg["latent_transmission"], 0.0, 1.0
        )
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R_init = check_non_negative("R0", cfg["R0"])
        if cfg.get("S0") is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R_init
        else:
            self.S0 = to_finite_float("S0", cfg["S0"])
        check_initial_conditions(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R_init},
        )
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number, inf when the infectious period is unbounded."""
        if self.gamma == 0.0:
            return math.inf
        k = self.latent_transmission
        contact = self.beta * self.r
        if k == 0.0:
            return contact / self.gamma
        if self.sigma == 0.0:
            return math.inf
        return contact * (k / self.sigma + 1.0 / self.gamma)

    def _rhs(self, y):
        """Right-hand side of the SEIR equations; y = [S, E, I, R]."""
        S, E, I, _ = y
        force = self.beta * self.r * S * (I + self.latent_transmission * E) / self.N
        return np.array(
            [
                -force,
                force - self.sigma * E,
                self.sigma * E - self.gamma * I,
                self.gamma * I,
            ]
        )

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            "S", "E", "I", "R", "time": daily numpy arrays;
            "R0_basic": float basic reproduction number.
        """
        traj = rk4_integrate(
            self._rhs, [self.S0, self.E0, self.I0, self.R_init], self.days, self.dt
        )
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "R0_basic": float(self.basic_reproduction_number),
        }
