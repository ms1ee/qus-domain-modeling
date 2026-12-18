"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations with contact rate r and transmission rate beta:
    force = beta * r * S * (I + rho * E) / N     (rho: infectiousness during incubation)
    dS/dt = -force
    dE/dt =  force - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
Basic reproduction number R0 = beta * r / gamma (independent of sigma).
"""
from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.ode_solver import integrate_daily
from validation import fill_susceptible, raise_if_invalid, validate_model_config

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR epidemic model with optional infectiousness during the latent period."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        fill_susceptible(cfg, ("E0", "I0", "R0"))
        raise_if_invalid(validate_model_config(
            cfg,
            rate_keys=("beta", "sigma", "gamma", "r", "latent_infectiousness"),
            compartment_keys=("S0", "E0", "I0", "R0"),
        ))
        self.config = cfg
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.latent_infectiousness = float(cfg["latent_infectiousness"])
        if self.gamma > 0:
            self.basic_reproduction_number = self.beta * self.r / self.gamma
        else:
            self.basic_reproduction_number = float("inf")

    def _rhs(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        s, e, i, _r = y
        force = self.beta * self.r * s * (i + self.latent_infectiousness * e) / self.N
        return np.array([
            -force,
            force - self.sigma * e,
            self.sigma * e - self.gamma * i,
            self.gamma * i,
        ])

    def run_simulation(self) -> Dict[str, Any]:
        """Integrate from day 0 to day `days`; return daily arrays and R0_basic."""
        traj = integrate_daily(self._rhs, [self.S0, self.E0, self.I0, self.R0],
                               self.days, self.dt)
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1),
            "R0_basic": float(self.basic_reproduction_number),
        }
