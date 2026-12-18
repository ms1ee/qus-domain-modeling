"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model.

Equations (contact-based force of infection):
    lambda = beta * r * S * (I + eps * E) / N
    dS/dt = -lambda
    dE/dt =  lambda - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``eps`` (config key ``latent_infectiousness``) is the relative infectiousness of
exposed individuals during the incubation period; the standard model uses 0.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import numpy as np

from models.base import (merge_config, require_dt, require_int, require_non_negative,
                         require_positive, rk4_integrate)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 0.1,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """Deterministic SEIR model integrated with RK4.

    If ``S0`` is not given, it is derived as N - E0 - I0 - R0 (so that the
    default configuration uses S0 = N - 1).
    """

    def __init__(self, config: Optional[Mapping[str, Any]] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.r = require_non_negative("r", cfg["r"])
        self.latent_infectiousness = require_non_negative(
            "latent_infectiousness", cfg["latent_infectiousness"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        if cfg.get("S0") is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = require_non_negative("S0", cfg["S0"])
        if self.S0 + self.E0 + self.I0 + self.R0 > self.N + 1e-9:
            raise ValueError("initial compartments must not exceed N")
        self.days = require_int("days", cfg["days"], minimum=1)
        self.dt = require_dt(cfg["dt"])

    def basic_reproduction_number(self) -> float:
        """Return R0 = beta * r / gamma."""
        return self.beta * self.r / self.gamma

    def _rhs(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        susceptible, exposed, infectious, _ = y
        force = self.beta * self.r * susceptible * (
            infectious + self.latent_infectiousness * exposed) / self.N
        return np.array([
            -force,
            force - self.sigma * exposed,
            self.sigma * exposed - self.gamma * infectious,
            self.gamma * infectious,
        ])

    def run_simulation(self) -> Dict[str, Any]:
        """Run the simulation.

        Returns a dict with arrays "S", "E", "I", "R", "time" (one value per day
        from day 0 to ``days``) and the float "R0_basic".
        """
        traj = rk4_integrate(self._rhs, [self.S0, self.E0, self.I0, self.R0],
                             self.days, self.dt)
        return {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number()),
        }
