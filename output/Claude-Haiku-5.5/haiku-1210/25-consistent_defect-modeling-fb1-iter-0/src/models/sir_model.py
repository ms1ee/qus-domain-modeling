"""Susceptible-Infected-Recovered (SIR) model with parameter validation.

Equations (frequency-dependent transmission):
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta / gamma (infinite when gamma = 0, where the
model reduces to the SI model).
The config key "R0" is the initial number of recovered individuals.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.ode_solver import integrate_daily
from validation import fill_susceptible, raise_if_invalid, validate_sir_config

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR epidemic model integrated with RK4 and reported daily."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        fill_susceptible(cfg, ("I0", "R0"))
        raise_if_invalid(validate_sir_config(cfg))
        self.config = cfg
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])  # initial recovered count (config semantics)
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        # Division-by-zero safe: gamma = 0 gives an infinite reproduction number.
        if self.gamma > 0:
            self.basic_reproduction_number = self.beta / self.gamma
        else:
            self.basic_reproduction_number = float("inf")
        self.R0_basic = self.basic_reproduction_number

    @property
    def is_si_equivalent(self) -> bool:
        """True when gamma = 0 and the model reduces to the SI model."""
        return self.gamma == 0

    def _rhs(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        s, i, _r = y
        infection = self.beta * s * i / self.N
        return np.array([-infection, infection - self.gamma * i, self.gamma * i])

    def run_simulation(self) -> Dict[str, Any]:
        """Integrate from day 0 to day `days`; return daily S, I, R and time arrays."""
        y0 = [self.S0, self.I0, self.R0]
        traj = integrate_daily(self._rhs, y0, self.days, self.dt)
        return {
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
            "time": np.arange(self.days + 1),
            "R0_basic": float(self.R0_basic),
        }
