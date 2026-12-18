"""Susceptible-Infectious (SI) model."""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import numpy as np

from .base import EpidemicModel, merge_config, to_float, to_int

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": None,  # defaults to N - I0 (= 9999 with the defaults)
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel(EpidemicModel):
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N.

    Parameters (config keys)
    ------------------------
    N : total population (10000)
    beta : transmission rate (0.01)
    r : contact rate (10)
    S0, I0 : initial susceptible and infectious counts (N - I0, 1)
    days : simulation length (200)
    dt : time step in days (0.1)
    """

    def __init__(self, config: Optional[Mapping[str, Any]] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        population = to_int(cfg["N"], "N", minimum=1)
        super().__init__("SI", population, cfg["days"], cfg["dt"])
        self.beta = to_float(cfg["beta"], "beta", minimum=0.0)
        self.contact_rate = to_float(cfg["r"], "contact rate r", minimum=0.0)
        self.initial_infectious = to_int(cfg["I0"], "I0", minimum=0)
        if cfg["S0"] is None:
            self.initial_susceptible = self.N - self.initial_infectious
        else:
            self.initial_susceptible = to_int(cfg["S0"], "S0", minimum=0)
        if self.initial_susceptible < 0 or self.initial_susceptible + self.initial_infectious > self.N:
            raise ValueError("S0 + I0 must not exceed N")

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        s, i = y
        new_infections = self.beta * self.contact_rate * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Integrate the SI equations.

        Returns
        -------
        dict
            ``"S"`` and ``"I"`` arrays (one value per day, day 0 to ``days``)
            plus ``"time"``.
        """
        y = self._integrate(self._rhs, [self.initial_susceptible, self.initial_infectious])
        return {"time": self._time_axis(), "S": y[:, 0].copy(), "I": y[:, 1].copy()}
