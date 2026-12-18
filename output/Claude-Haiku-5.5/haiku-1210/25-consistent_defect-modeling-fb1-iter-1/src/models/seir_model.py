"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Per-day equations with contact rate r, transmission rate beta, incubation-to-
infectious rate sigma and recovery rate gamma::

    force = r * beta * (I + eps * E) / N
    dS/dt = -force * S
    dE/dt =  force * S - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``eps`` (config key ``exposed_infectiousness``) is the relative infectiousness
of exposed (latent) individuals; 0 means latent individuals do not transmit.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from .numerics import integrate_daily
from .validation import (check_compartments, check_population, check_rate,
                         check_time, is_number, merge_config,
                         raise_on_errors, safe_ratio)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,          # None -> N - E0 - I0 - R0 (PRD: N - 1)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "exposed_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR epidemic model with optional latent-period infectiousness."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Create and validate the model.

        Args:
            config: Optional overrides of DEFAULT_CONFIG.

        Raises:
            ValueError: If any parameter or initial condition is invalid.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        if (cfg["S0"] is None and is_number(cfg["N"])
                and all(is_number(cfg[k]) for k in ("E0", "I0", "R0"))):
            cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
        raise_on_errors(
            check_population(cfg["N"])
            + check_rate("beta", cfg["beta"])
            + check_rate("sigma", cfg["sigma"])
            + check_rate("gamma", cfg["gamma"])
            + check_rate("r", cfg["r"])
            + check_rate("exposed_infectiousness", cfg["exposed_infectiousness"])
            + check_time(cfg["days"], cfg["dt"])
            + check_compartments(cfg["N"], {"S0": cfg["S0"], "E0": cfg["E0"],
                                            "I0": cfg["I0"], "R0": cfg["R0"]})
        )
        self.config = cfg
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.eps = float(cfg["exposed_infectiousness"])
        self.S0 = float(cfg["S0"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.R0_initial = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.basic_reproduction_number = self._basic_reproduction()

    def _basic_reproduction(self) -> float:
        """Next-generation basic reproduction number r*beta*(1/gamma + eps/sigma)."""
        base = self.r * self.beta
        value = safe_ratio(base, self.gamma)
        if self.eps != 0:
            value = value + self.eps * safe_ratio(base, self.sigma)
        return float(value)

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        S, E, I, _ = y
        new_exposures = self.r * self.beta * (I + self.eps * E) / self.N * S
        progressions = self.sigma * E
        recoveries = self.gamma * I
        return np.array([-new_exposures,
                         new_exposures - progressions,
                         progressions - recoveries,
                         recoveries])

    def run_simulation(self) -> Dict[str, Any]:
        """Integrate the model.

        Returns:
            Dict with arrays "S", "E", "I", "R", "time" (one value per day
            from day 0 to ``days``) and float "R0_basic".
        """
        traj = integrate_daily(self._rhs,
                               [self.S0, self.E0, self.I0, self.R0_initial],
                               self.days, self.dt)
        return {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
