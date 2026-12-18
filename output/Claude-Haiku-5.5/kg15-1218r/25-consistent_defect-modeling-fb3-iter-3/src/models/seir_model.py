"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (effective contact rate k = beta * r, latent infectivity c):
    force = k * S * (I + c * E) / N
    dS/dt = -force
    dE/dt =  force - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

Basic reproduction number:
    R0 = beta * r * (c / sigma + 1 / gamma)
which reduces to beta * r / gamma when the latent period is non-infectious (c = 0).
"""

from __future__ import annotations

import logging
import math

import numpy as np

from models.base import EpidemicModel, default_susceptible, merge_config, rk4_integrate
from validation import ParameterValidator, raise_on_errors

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,  # None -> N - E0 - I0 - R0 (= N - 1 with defaults)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_infectivity": 0.0,  # 0 = exposed individuals are not infectious
}


def basic_reproduction_number(beta: float, r: float, sigma: float, gamma: float, c: float) -> float:
    """Basic reproduction number with guards against division by zero."""
    if gamma <= 0:
        return math.inf
    latent_term = 0.0
    if c > 0:
        if sigma <= 0:
            return math.inf
        latent_term = c / sigma
    return beta * r * (latent_term + 1.0 / gamma)


class SEIRModel(EpidemicModel):
    """SEIR model with optional infectiousness during the latent period."""

    def __init__(self, config=None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        if cfg["S0"] is None:
            cfg["S0"] = default_susceptible(cfg["N"], cfg["E0"], cfg["I0"], cfg["R0"])
        validator = ParameterValidator()
        errors = validator.validate_config(
            cfg,
            rate_bounds={
                "beta": 1.0,
                "sigma": 1.0,
                "gamma": 1.0,
                "r": None,
                "latent_infectivity": 1.0,
            },
            compartments=("S0", "E0", "I0", "R0"),
        )
        raise_on_errors("SEIR", errors)

        super().__init__("SEIR", int(cfg["N"]), int(cfg["days"]), float(cfg["dt"]))
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.contact_rate = float(cfg["r"])
        self.latent_infectivity = float(cfg["latent_infectivity"])
        self.initial_susceptible = float(cfg["S0"])
        self.initial_exposed = float(cfg["E0"])
        self.initial_infectious = float(cfg["I0"])
        self.initial_recovered = float(cfg["R0"])
        self.basic_reproduction_number = basic_reproduction_number(
            self.beta, self.contact_rate, self.sigma, self.gamma, self.latent_infectivity
        )

    def run_simulation(self) -> dict:
        """Integrate the SEIR system.

        Returns arrays S, E, I, R and time (one value per day), plus
        "R0_basic" (float) with the basic reproduction number.
        """
        N = float(self.N)
        k = self.beta * self.contact_rate
        sigma = self.sigma
        gamma = self.gamma
        c = self.latent_infectivity

        def rhs(y: np.ndarray) -> np.ndarray:
            s, e, i, _ = y
            force = k * s * (i + c * e) / N
            return np.array([-force, force - sigma * e, sigma * e - gamma * i, gamma * i])

        traj = rk4_integrate(
            rhs,
            [self.initial_susceptible, self.initial_exposed, self.initial_infectious, self.initial_recovered],
            self.simulation_days,
            self.time_step,
        )
        return {
            "time": self.time_axis(),
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "R0_basic": self.basic_reproduction_number,
        }
