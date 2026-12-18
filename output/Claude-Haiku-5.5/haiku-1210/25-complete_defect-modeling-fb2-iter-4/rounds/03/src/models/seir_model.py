"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

The model is advanced with a discrete forward-Euler time stepping scheme
(one day per step by default), matching the discrete-time simulation
described in the PRD.
"""

import logging

import numpy as np

from models.base import (EpidemicModel, merge_config, require_positive)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectious": False,
}


class SEIRModel(EpidemicModel):
    """SEIR model.

    If ``latent_infectious`` is True, exposed (latent) individuals also
    contribute to transmission with the same weight as infectious ones.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        population = require_positive("N", cfg["N"])
        self.beta = require_positive("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        s0 = require_positive("S0", cfg["S0"], allow_zero=True)
        e0 = require_positive("E0", cfg["E0"], allow_zero=True)
        i0 = require_positive("I0", cfg["I0"], allow_zero=True)
        initial_recovered = require_positive("R0", cfg["R0"], allow_zero=True)
        total = s0 + e0 + i0 + initial_recovered
        if abs(total - population) > 1e-6 * max(population, 1.0):
            logger.warning("initial compartments sum to %s, N is %s",
                           total, population)
        super().__init__("SEIR", population, cfg["days"], cfg["dt"])
        self.N = population
        self.S0 = s0
        self.E0 = e0
        self.I0 = i0
        self.initial_recovered = initial_recovered
        self.latent_infectious = bool(cfg["latent_infectious"])
        self.basic_reproduction_number = self.beta / self.gamma

    def _deriv(self, y):
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        latent_weight = 1.0 if self.latent_infectious else 0.0
        force = self.beta * s * (i + latent_weight * e) / self.N
        return np.array([
            -force,
            force - self.sigma * e,
            self.sigma * e - self.gamma * i,
            self.gamma * i,
        ])

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with numpy arrays "S", "E", "I", "R", "time" and the
        float "R0_basic" (beta / gamma).
        """
        traj = self.integrate_euler(
            self._deriv,
            [self.S0, self.E0, self.I0, self.initial_recovered],
        )
        return {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": self.time_axis(),
            "R0_basic": float(self.basic_reproduction_number),
        }
