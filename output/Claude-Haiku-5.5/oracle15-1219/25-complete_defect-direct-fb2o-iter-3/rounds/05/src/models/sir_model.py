"""Susceptible-Infectious-Recovered (SIR) model."""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import numpy as np

from models.common import (check_number, check_population_split,
                           check_time_settings, integrate, merge_config)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model: dS/dt = -beta*S*I/N, dI/dt = beta*S*I/N - gamma*I, dR/dt = gamma*I.

    The config key ``R0`` is the initial recovered count; the basic
    reproduction number beta/gamma is exposed as
    ``basic_reproduction_number``.
    """

    def __init__(self, config: Optional[Mapping[str, Any]] = None) -> None:
        """Create the model and validate its parameters.

        Raises:
            ValueError: on invalid parameters or inconsistent initial values.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0, strict=True)
        self.S0 = check_number("S0", cfg["S0"], minimum=0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        self.R0 = check_number("R0", cfg["R0"], minimum=0)
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        check_population_split(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        self.basic_reproduction_number = self.beta / self.gamma
        self.S: Optional[np.ndarray] = None
        self.I: Optional[np.ndarray] = None
        self.R: Optional[np.ndarray] = None

    def _derivative(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        s, i, r = y
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Integrate the model and return daily S, I and R values."""
        traj = integrate(self._derivative, [self.S0, self.I0, self.R0],
                         self.days, self.dt)
        self.S = traj[:, 0].copy()
        self.I = traj[:, 1].copy()
        self.R = traj[:, 2].copy()
        return {"S": self.S.copy(), "I": self.I.copy(), "R": self.R.copy()}
