"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model."""
from __future__ import annotations

import math
from typing import Any, Dict, Optional

import numpy as np

from .base import EpidemicModel, fill_default_susceptible, integrate_ode
from .parameter_validator import ParameterValidator

DEFAULT_CONFIG: Dict[str, Any] = {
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
    "latent_infectiousness": False,
    "latent_factor": 0.5,
}


class SEIRModel(EpidemicModel):
    """SEIR model with optional infectiousness during the latent period.

    Force of infection: beta * r * (I + f * E) * S / N, where f = latent_factor
    when latent_infectiousness is True and f = 0 otherwise.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        user_cfg = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_cfg)
        fill_default_susceptible(user_cfg, cfg, ["E0", "I0", "R0"])
        result = ParameterValidator().validate_seir(cfg)
        if not result.is_valid:
            raise ValueError(f"invalid SEIR parameters: {result.error_message}")
        super().__init__("SEIR", cfg["days"], cfg["dt"])
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.contact_rate = float(cfg["r"])
        self.latent_infectiousness = bool(cfg["latent_infectiousness"])
        self.latent_factor = float(cfg["latent_factor"]) if self.latent_infectiousness else 0.0
        self.S0 = float(cfg["S0"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.initial_recovered = float(cfg["R0"])
        self.basic_reproduction_number = self._compute_r0()

    def _compute_r0(self) -> float:
        """Basic reproduction number R0 = beta*r*(1/gamma + f/sigma)."""
        if self.gamma <= 0:
            return math.inf
        value = 1.0 / self.gamma
        if self.latent_factor > 0 and self.sigma > 0:
            value += self.latent_factor / self.sigma
        return self.beta * self.contact_rate * value

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        infectious = i + self.latent_factor * e
        new_infections = self.beta * self.contact_rate * infectious * s / self.N
        return np.array([-new_infections,
                         new_infections - self.sigma * e,
                         self.sigma * e - self.gamma * i,
                         self.gamma * i])

    def run_simulation(self) -> dict:
        """Simulate from day 0 to day ``duration_days``.

        Returns:
            dict with numpy arrays "S", "E", "I", "R", "time" and the float
            "R0_basic" (basic reproduction number).
        """
        init = [self.S0, self.E0, self.I0, self.initial_recovered]
        traj = integrate_ode(self._derivative, init, self.duration_days, self.time_step)
        time = np.arange(self.duration_days + 1, dtype=float)
        return {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": time,
            "R0_basic": float(self.basic_reproduction_number),
        }
