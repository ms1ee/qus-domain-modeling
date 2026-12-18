"""Deterministic SIR (Susceptible-Infectious-Recovered) model with validation."""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.integrator import rk4_integrate
from models.validation import raise_if_invalid, validate_sir_config
from project_config import DEFAULT_SIR_CONFIG


class SIRModel:
    """SIR model: dS/dt = -beta*S*I/N, dI/dt = beta*S*I/N - gamma*I, dR/dt = gamma*I.

    Configuration keys: N, beta, gamma, S0, I0, R0 (initial recovered count), days, dt.
    The basic reproduction number is available as ``basic_reproduction_number``.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        if config is not None and not isinstance(config, dict):
            raise ValueError("config must be a dictionary or None")
        cfg = {**DEFAULT_SIR_CONFIG, **(config or {})}
        # Raises ValueError with specific messages for invalid parameters
        # (negative values, gamma=0, abnormal initial conditions, bad time settings).
        raise_if_invalid(validate_sir_config(cfg))

        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.initial_recovered = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        # R0 = beta / gamma; gamma > 0 is guaranteed by validation.
        self.basic_reproduction_number = self.beta / self.gamma

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Integrate the SIR model; returns daily arrays under keys S, I, R."""
        if self.gamma <= 0:
            raise ValueError("gamma must be positive to run the SIR model")
        population = float(self.N)

        def rhs(_t: float, y: np.ndarray) -> np.ndarray:
            s, i, _r = y
            infection = self.beta * s * i / population
            return np.array([-infection, infection - self.gamma * i, self.gamma * i])

        traj = rk4_integrate(
            rhs,
            [self.S0, self.I0, self.initial_recovered],
            self.days,
            self.dt,
        )
        return {
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
