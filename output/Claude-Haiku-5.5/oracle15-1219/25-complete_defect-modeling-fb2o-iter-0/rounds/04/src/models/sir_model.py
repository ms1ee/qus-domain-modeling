"""Susceptible-Infectious-Recovered (SIR) model."""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import numpy as np

from .base_model import (
    EpidemicModel,
    check_population_split,
    merge_config,
    rk4_integrate,
    validate_non_negative,
    validate_positive,
)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,  # None -> N - I0 - R0
    "I0": 1,
    "R0": 0,  # initial recovered count
    "days": 100,
    "dt": 1.0,
}


class SIRModel(EpidemicModel):
    """SIR model: dS/dt=-beta*S*I/N, dI/dt=beta*S*I/N-gamma*I, dR/dt=gamma*I.

    Config keys: N, beta, gamma, S0, I0, R0 (initial recovered), days, dt.
    The basic reproduction number is R0 = beta / gamma.
    """

    def __init__(self, config: Optional[Mapping[str, Any]] = None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        if cfg["S0"] is None:
            cfg["S0"] = cfg["N"] - cfg["I0"] - cfg["R0"]
        super().__init__("SIR", cfg["N"], cfg["days"], cfg["dt"])
        self.beta = validate_non_negative(cfg["beta"], "beta")
        self.gamma = validate_positive(cfg["gamma"], "gamma")
        self.initial_susceptible = validate_non_negative(cfg["S0"], "S0")
        self.initial_infectious = validate_non_negative(cfg["I0"], "I0")
        self.initial_recovered = validate_non_negative(cfg["R0"], "R0")
        check_population_split(
            self.N,
            {
                "S0": self.initial_susceptible,
                "I0": self.initial_infectious,
                "R0": self.initial_recovered,
            },
        )
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        s, i, _ = y
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns:
            dict with keys "S", "I", "R": arrays with one value per day (days 0..days).
        """
        out = rk4_integrate(
            self._derivative,
            [self.initial_susceptible, self.initial_infectious, self.initial_recovered],
            self.days,
            self.dt,
        )
        return {"S": out[:, 0].copy(), "I": out[:, 1].copy(), "R": out[:, 2].copy()}
