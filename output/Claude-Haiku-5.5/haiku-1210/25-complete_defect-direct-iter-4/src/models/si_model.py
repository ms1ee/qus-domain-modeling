"""Susceptible-Infectious (SI) model.

Equations (mass action with contact rate r):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

from __future__ import annotations

import numpy as np

from .common import (check_population, get_float, merge_config,
                     rk4_integrate, validate_days, validate_dt)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": None,
    "I0": 1.0,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI epidemic model integrated with fixed-step RK4."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: Optional mapping with keys N, beta, r, S0, I0, days, dt.
                S0 defaults to N - I0.

        Raises:
            ValueError: On invalid or inconsistent parameters.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = get_float(cfg, "N", minimum=0, strict=True)
        self.beta = get_float(cfg, "beta", minimum=0)
        self.r = get_float(cfg, "r", minimum=0)
        self.I0 = get_float(cfg, "I0", minimum=0)
        if cfg.get("S0") is None:
            cfg["S0"] = self.N - self.I0
        self.S0 = get_float(cfg, "S0", minimum=0)
        check_population(self.N, self.S0, self.I0)
        self.days = validate_days(cfg["days"])
        validate_dt(cfg["dt"])
        self.dt = float(cfg["dt"])
        self.config = cfg

    def _rhs(self, t, y):
        """Right-hand side of the SI equations."""
        S, I = y
        infection = self.beta * self.r * S * I / self.N
        return np.array([-infection, infection])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns:
            dict with numpy arrays "S" and "I" (one value per day, day 0 to
            ``days``), plus "time".
        """
        y = rk4_integrate(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": y[:, 0].copy(),
            "I": y[:, 1].copy(),
        }
