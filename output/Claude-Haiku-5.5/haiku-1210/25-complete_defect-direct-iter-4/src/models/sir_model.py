"""Susceptible-Infectious-Recovered (SIR) model.

Equations (mass action):
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
The basic reproduction number is R0 = beta / gamma.
"""

from __future__ import annotations

import numpy as np

from .common import (check_population, get_float, merge_config,
                     rk4_integrate, validate_days, validate_dt)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR epidemic model integrated with fixed-step RK4.

    The config key ``R0`` is the initial number of recovered individuals.
    The basic reproduction number is returned by
    :meth:`basic_reproduction_number`.
    """

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: Optional mapping with keys N, beta, gamma, S0, I0, R0
                (initial recovered), days, dt. S0 defaults to N - I0 - R0.

        Raises:
            ValueError: On invalid or inconsistent parameters.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = get_float(cfg, "N", minimum=0, strict=True)
        self.beta = get_float(cfg, "beta", minimum=0)
        self.gamma = get_float(cfg, "gamma", minimum=0, strict=True)
        self.I0 = get_float(cfg, "I0", minimum=0)
        self.R_init = get_float(cfg, "R0", minimum=0)
        if cfg.get("S0") is None:
            cfg["S0"] = self.N - self.I0 - self.R_init
        self.S0 = get_float(cfg, "S0", minimum=0)
        check_population(self.N, self.S0, self.I0, self.R_init)
        self.days = validate_days(cfg["days"])
        validate_dt(cfg["dt"])
        self.dt = float(cfg["dt"])
        self.config = cfg

    def basic_reproduction_number(self) -> float:
        """Return the basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def _rhs(self, t, y):
        """Right-hand side of the SIR equations."""
        S, I, _ = y
        infection = self.beta * S * I / self.N
        return np.array([-infection,
                         infection - self.gamma * I,
                         self.gamma * I])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns:
            dict with numpy arrays "S", "I", "R" (one value per day, day 0 to
            ``days``), plus "time".
        """
        y = rk4_integrate(self._rhs,
                          [self.S0, self.I0, self.R_init],
                          self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": y[:, 0].copy(),
            "I": y[:, 1].copy(),
            "R": y[:, 2].copy(),
        }
