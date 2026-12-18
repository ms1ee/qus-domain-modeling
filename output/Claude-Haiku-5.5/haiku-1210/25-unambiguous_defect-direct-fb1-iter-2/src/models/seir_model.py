"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (per day), with lam = beta * r * S * (I + k * E) / N:
    dS/dt = -lam
    dE/dt =  lam - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

k (config key "latent_infectiousness") is the relative infectiousness of exposed
individuals during the incubation period; k = 0 means no latent transmission.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import numpy as np

from .ode_utils import check_float, integrate_daily, validate_time_settings

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 1.0,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model with optional infectiousness during the incubation period.

    Attributes:
        N: total population.
        R0_basic: basic reproduction number beta * r / gamma.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = check_float("N", cfg["N"], minimum=0.0, strict_min=True)
        self.beta = check_float("beta", cfg["beta"], minimum=0.0)
        self.sigma = check_float("sigma", cfg["sigma"], minimum=0.0)
        self.gamma = check_float("gamma", cfg["gamma"], minimum=0.0, strict_min=True)
        self.r = check_float("r", cfg["r"], minimum=0.0)
        self.latent_infectiousness = check_float(
            "latent_infectiousness", cfg["latent_infectiousness"], minimum=0.0
        )
        self.E0 = check_float("E0", cfg["E0"], minimum=0.0)
        self.I0 = check_float("I0", cfg["I0"], minimum=0.0)
        self.R0 = check_float("R0", cfg["R0"], minimum=0.0)
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = check_float("S0", cfg["S0"], minimum=0.0)
        if self.S0 < 0.0 or self.S0 + self.E0 + self.I0 + self.R0 > self.N * (1.0 + 1e-9):
            raise ValueError("initial compartments exceed the total population N")
        self.R0_basic = self.beta * self.r / self.gamma
        self.days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])

    def _derivatives(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        susceptible, exposed, infected, _recovered = y
        infection = (
            self.beta
            * self.r
            * susceptible
            * (infected + self.latent_infectiousness * exposed)
            / self.N
        )
        progression = self.sigma * exposed
        recovery = self.gamma * infected
        return np.array([-infection, infection - progression, progression - recovery, recovery])

    def run_simulation(self) -> Dict[str, Any]:
        """Run the simulation.

        Returns:
            dict with keys "S", "E", "I", "R", "time" (numpy arrays, day 0..days)
            and "R0_basic" (float).
        """
        states = integrate_daily(
            self._derivatives,
            [self.S0, self.E0, self.I0, self.R0],
            self.days,
            self.dt,
        )
        logger.info("SEIR simulation finished: R0=%.3f", self.R0_basic)
        return {
            "S": states[:, 0].copy(),
            "E": states[:, 1].copy(),
            "I": states[:, 2].copy(),
            "R": states[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.R0_basic),
        }
