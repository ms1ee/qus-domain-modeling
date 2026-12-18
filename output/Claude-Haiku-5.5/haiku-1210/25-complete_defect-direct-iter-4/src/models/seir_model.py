"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (mass action):
    dS/dt = -beta * S * (I + k * E) / N
    dE/dt =  beta * S * (I + k * E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
where k = ``latent_infectiousness`` (0 means exposed individuals do not
transmit; the default). The basic reproduction number is beta / gamma.
"""

from __future__ import annotations

import numpy as np

from .common import (check_population, get_float, merge_config,
                     rk4_integrate, validate_days, validate_dt)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "latent_infectiousness": 0.0,
    "days": 160,
    "dt": 1.0,
}


class SEIRModel:
    """SEIR epidemic model integrated with fixed-step RK4."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: Optional mapping. With ``config=None`` the PRD parameters
                are used: N=10000, S0=N-1, E0=0, I0=1, R0=0, beta=0.03,
                sigma=0.1, gamma=0.1, 160 days.

        Raises:
            ValueError: On invalid or inconsistent parameters.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = get_float(cfg, "N", minimum=0, strict=True)
        self.beta = get_float(cfg, "beta", minimum=0)
        self.sigma = get_float(cfg, "sigma", minimum=0, strict=True)
        self.gamma = get_float(cfg, "gamma", minimum=0, strict=True)
        self.E0 = get_float(cfg, "E0", minimum=0)
        self.I0 = get_float(cfg, "I0", minimum=0)
        self.R_init = get_float(cfg, "R0", minimum=0)
        self.latent_infectiousness = get_float(
            cfg, "latent_infectiousness", minimum=0)
        if cfg.get("S0") is None:
            cfg["S0"] = self.N - self.E0 - self.I0 - self.R_init
        self.S0 = get_float(cfg, "S0", minimum=0)
        check_population(self.N, self.S0, self.E0, self.I0, self.R_init)
        self.days = validate_days(cfg["days"])
        validate_dt(cfg["dt"])
        self.dt = float(cfg["dt"])
        self.config = cfg

    def basic_reproduction_number(self) -> float:
        """Return the basic reproduction number beta / gamma."""
        return self.beta / self.gamma

    def _rhs(self, t, y):
        """Right-hand side of the SEIR equations."""
        S, E, I, _ = y
        force = self.beta * S * (I + self.latent_infectiousness * E) / self.N
        return np.array([-force,
                         force - self.sigma * E,
                         self.sigma * E - self.gamma * I,
                         self.gamma * I])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns:
            dict with numpy arrays "S", "E", "I", "R", "time" (one value per
            day, day 0 to ``days``) and the float "R0_basic" = beta / gamma.
        """
        y = rk4_integrate(self._rhs,
                          [self.S0, self.E0, self.I0, self.R_init],
                          self.days, self.dt)
        return {
            "S": y[:, 0].copy(),
            "E": y[:, 1].copy(),
            "I": y[:, 2].copy(),
            "R": y[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number()),
        }
