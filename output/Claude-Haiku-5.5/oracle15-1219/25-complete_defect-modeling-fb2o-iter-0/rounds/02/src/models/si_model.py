"""Susceptible-Infectious (SI) model."""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import numpy as np

from .base_model import (
    EpidemicModel,
    check_population_split,
    merge_config,
    rk4_integrate,
    validate_non_negative,
)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": None,  # None -> N - I0
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel(EpidemicModel):
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N.

    Config keys: N, beta, r, S0, I0, days, dt.
    """

    def __init__(self, config: Optional[Mapping[str, Any]] = None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        if cfg["S0"] is None:
            cfg["S0"] = cfg["N"] - cfg["I0"]
        super().__init__("SI", cfg["N"], cfg["days"], cfg["dt"])
        self.beta = validate_non_negative(cfg["beta"], "beta")
        self.contact_rate = validate_non_negative(cfg["r"], "r")
        self.initial_susceptible = validate_non_negative(cfg["S0"], "S0")
        self.initial_infectious = validate_non_negative(cfg["I0"], "I0")
        check_population_split(
            self.N,
            {"S0": self.initial_susceptible, "I0": self.initial_infectious},
        )

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        s, i = y
        new_infections = self.beta * self.contact_rate * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns:
            dict with keys "S" and "I": arrays with one value per day (days 0..days).
        """
        out = rk4_integrate(
            self._derivative,
            [self.initial_susceptible, self.initial_infectious],
            self.days,
            self.dt,
        )
        return {"S": out[:, 0].copy(), "I": out[:, 1].copy()}
