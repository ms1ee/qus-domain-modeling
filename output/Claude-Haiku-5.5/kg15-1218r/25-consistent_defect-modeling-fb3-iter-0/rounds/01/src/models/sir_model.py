"""SIR (Susceptible-Infectious-Recovered) epidemic model."""
from __future__ import annotations

import math
from typing import Any, Dict, Optional

import numpy as np

from .base import EpidemicModel, fill_default_susceptible, integrate_ode
from .parameter_validator import ParameterValidator

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel(EpidemicModel):
    """SIR model. ``R0`` in the config is the initial recovered count.

    A recovery rate gamma = 0 is a valid boundary case: no recovery occurs,
    the model reduces to the SI model and the basic reproduction number is
    reported as infinity (no division by zero is performed).
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        user_cfg = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_cfg)
        fill_default_susceptible(user_cfg, cfg, ["I0", "R0"])
        result = ParameterValidator().validate_sir(cfg)
        if not result.is_valid:
            raise ValueError(f"invalid SIR parameters: {result.error_message}")
        super().__init__("SIR", cfg["days"], cfg["dt"])
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.initial_recovered = float(cfg["R0"])
        self.is_si_limit = self.gamma == 0.0
        if self.gamma > 0:
            self.basic_reproduction_number = self.beta / self.gamma
        else:
            self.basic_reproduction_number = math.inf

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        new_infections = self.beta * s * i / self.N
        return np.array([-new_infections,
                         new_infections - self.gamma * i,
                         self.gamma * i])

    def run_simulation(self) -> dict:
        """Simulate from day 0 to day ``duration_days``.

        Returns:
            dict with numpy arrays "S", "I", "R" (one value per day).
        """
        traj = integrate_ode(self._derivative,
                             [self.S0, self.I0, self.initial_recovered],
                             self.duration_days, self.time_step)
        return {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]}
