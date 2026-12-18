"""SI (Susceptible-Infectious) epidemic model.

Dynamics with contact rate r and transmission probability beta:
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

from __future__ import annotations

import numpy as np

from models.base_model import (
    EpidemicModel,
    merge_config,
    parse_numeric,
    raise_if_errors,
    time_errors,
    validate_compartments,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


def validate_si_config(cfg: dict) -> list:
    """Return a list of parameter error messages (empty when valid)."""
    values, errors = parse_numeric(cfg, ["N", "beta", "r", "S0", "I0"])
    errors.extend(time_errors(cfg.get("days"), cfg.get("dt")))
    if errors:
        return errors
    total = values["N"]
    if total <= 0 or total != int(total):
        errors.append(f"population N must be a positive integer, got {total:g}")
    if values["beta"] < 0:
        errors.append(f"negative transmission rate: beta must be >= 0, got {values['beta']:g}")
    if values["r"] < 0:
        errors.append(f"negative contact rate: r must be >= 0, got {values['r']:g}")
    errors.extend(validate_compartments(total, {"S": values["S0"], "I": values["I0"]}))
    return errors


class SIModel(EpidemicModel):
    """Susceptible-Infectious model simulated with RK4 integration."""

    def __init__(self, config=None) -> None:
        self.config = merge_config(DEFAULT_CONFIG, config)
        raise_if_errors(validate_si_config(self.config))
        cfg = self.config
        super().__init__("SI", cfg["days"], cfg["dt"])
        self.N = int(cfg["N"])
        self.total_population = self.N
        self.transmission_rate = float(cfg["beta"])
        self.contact_rate = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])

    def _derivatives(self, state) -> np.ndarray:
        s, i = state
        new_infections = self.transmission_rate * self.contact_rate * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Simulate ``days`` days; returns S and I arrays (one value per day, day 0 included)."""
        history = self.integrate(self._derivatives, [self.S0, self.I0])
        return {
            "time": np.arange(self.days + 1),
            "S": history[:, 0].copy(),
            "I": history[:, 1].copy(),
        }
