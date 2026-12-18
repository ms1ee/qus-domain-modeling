"""SI (Susceptible-Infectious) epidemic model."""
from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from .base import EpidemicModel, fill_default_susceptible, integrate_ode
from .parameter_validator import ParameterValidator

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel(EpidemicModel):
    """SI model with force of infection beta * r * S * I / N."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        user_cfg = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_cfg)
        fill_default_susceptible(user_cfg, cfg, ["I0"])
        result = ParameterValidator().validate_si(cfg)
        if not result.is_valid:
            raise ValueError(f"invalid SI parameters: {result.error_message}")
        super().__init__("SI", cfg["days"], cfg["dt"])
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.contact_rate = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        s, i = y
        new_infections = self.beta * self.contact_rate * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Simulate from day 0 to day ``duration_days``.

        Returns:
            dict with numpy arrays "S" and "I" (one value per day).
        """
        traj = integrate_ode(self._derivative, [self.S0, self.I0],
                             self.duration_days, self.time_step)
        return {"S": traj[:, 0], "I": traj[:, 1]}
