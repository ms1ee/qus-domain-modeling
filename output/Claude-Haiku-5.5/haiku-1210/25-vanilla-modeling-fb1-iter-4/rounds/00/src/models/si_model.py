"""Susceptible-Infectious (SI) model."""
from __future__ import annotations

from typing import Optional

import numpy as np

import validation as val
from models.base_model import CompartmentModel, rk4_integrate, time_axis

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": None,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


def build_si_config(config: Optional[dict] = None) -> dict:
    """Merge user values into the defaults and derive S0 when it is not given."""
    cfg = dict(DEFAULT_CONFIG)
    if config:
        cfg.update(config)
    if cfg["S0"] is None:
        cfg["S0"] = cfg["N"] - cfg["I0"]
    return cfg


def validate_si_config(cfg: dict) -> list:
    """Return the list of validation results for an SI configuration."""
    results = [
        val.check_population(cfg["N"]),
        val.check_non_negative("beta (transmission rate)", cfg["beta"]),
        val.check_non_negative("r (contact rate)", cfg["r"]),
        val.check_time_parameters(cfg["days"], cfg["dt"]),
    ]
    if results[0].isValid:
        results.append(val.check_initial_conditions(int(cfg["N"]), {"S0": cfg["S0"], "I0": cfg["I0"]}))
    return results


class SIModel(CompartmentModel):
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N."""

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = build_si_config(config)
        val.ensure_valid(validate_si_config(cfg))
        super().__init__("SI", cfg["N"], cfg["days"], cfg["dt"])
        self.beta = float(cfg["beta"])
        self.contact_rate = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.config = cfg

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        s, i = y
        new_infections = self.beta * self.contact_rate * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Simulate for ``simulation_days`` days; returns S, I and time arrays."""
        states = rk4_integrate(self._derivative, [self.S0, self.I0], self.simulation_days, self.time_step)
        return {
            "time": time_axis(self.simulation_days),
            "S": states[:, 0].copy(),
            "I": states[:, 1].copy(),
        }
