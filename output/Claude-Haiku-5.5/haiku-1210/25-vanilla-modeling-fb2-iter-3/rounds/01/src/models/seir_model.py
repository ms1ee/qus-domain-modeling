"""Standard SEIR model with optional infectiousness during the incubation (latent) period."""

from __future__ import annotations

import numpy as np

from .base import BaseModel, complete_susceptible, integrate_rk4
from .validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "infectious_in_incubation": False,
    "latent_infectivity": 1.0,
}


class SEIRModel(BaseModel):
    """SEIR dynamics with force of infection beta*r*S*(I + k*E)/N.

    k = latent_infectivity when infectious_in_incubation is True, otherwise k = 0.
    """

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        cfg = complete_susceptible(cfg, user, ("E0", "I0", "R0"))
        ParameterValidator().ensure_valid(cfg)
        super().__init__("SEIR", int(cfg["N"]), int(cfg["days"]), float(cfg["dt"]))
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.contact_rate = self.r
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.infectious_in_incubation = bool(cfg["infectious_in_incubation"])
        self.latent_infectivity = float(cfg["latent_infectivity"])
        self.initial_state = np.array(
            [cfg["S0"], cfg["E0"], cfg["I0"], cfg["R0"]], dtype=float)
        self.config = cfg

    @property
    def basic_reproduction_number(self) -> float:
        """R0 = beta*r*(k/sigma + 1/gamma); k = 0 when latent cases are not infectious."""
        k = self.latent_infectivity if self.infectious_in_incubation else 0.0
        return self.beta * self.r * (k / self.sigma + 1.0 / self.gamma)

    def _derivative(self, state: np.ndarray) -> np.ndarray:
        s, e, i, _ = state
        k = self.latent_infectivity if self.infectious_in_incubation else 0.0
        infection = self.beta * self.contact_rate * s * (i + k * e) / self.N
        return np.array([
            -infection,
            infection - self.sigma * e,
            self.sigma * e - self.gamma * i,
            self.gamma * i,
        ])

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays S, E, I, R, time and the float "R0_basic"."""
        history = integrate_rk4(self._derivative, self.initial_state, self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": history[:, 0],
            "E": history[:, 1],
            "I": history[:, 2],
            "R": history[:, 3],
            "R0_basic": float(self.basic_reproduction_number),
        }
