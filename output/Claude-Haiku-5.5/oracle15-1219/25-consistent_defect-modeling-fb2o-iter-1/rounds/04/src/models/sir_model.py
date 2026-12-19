"""Susceptible-Infectious-Recovered (SIR) model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma, which is undefined for
gamma = 0 (division by zero). A recovery rate of zero is therefore rejected
with a clear ``ValueError`` instead of being silently accepted. Negative beta
or gamma values are rejected in the same way.
The equations are advanced with explicit Euler steps of size ``dt`` (days).
"""

from __future__ import annotations

import math
from typing import Any, Dict, Optional

from models.base import Model, merge_config
from models.ode_utils import euler_daily
from models.validation import CATEGORY_RANGE, ParameterValidator

SIR_DEFAULTS: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,  # initial number of recovered individuals
    "days": 100,
    "dt": 1.0,
}

GAMMA_ZERO_MESSAGE = (
    "gamma must be strictly positive: with gamma = 0 the basic reproduction "
    "number R0 = beta/gamma is undefined (division by zero)"
)


def basic_reproduction_number(beta: float, gamma: float) -> float:
    """Return beta / gamma.

    Raises
    ------
    ValueError
        If gamma is zero (division by zero) or negative.
    """
    if gamma == 0:
        raise ValueError(GAMMA_ZERO_MESSAGE)
    if gamma < 0:
        raise ValueError(f"gamma must be non-negative, got {gamma}")
    return beta / gamma


class SIRModel(Model):
    """SIR model with mass-action transmission and linear recovery."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = merge_config(SIR_DEFAULTS, config)
        validator = ParameterValidator()
        validator.check_population("N", cfg["N"])
        validator.check_rate("beta", cfg["beta"])
        validator.check_rate("gamma", cfg["gamma"])
        if validator._is_real(cfg["gamma"]) and cfg["gamma"] == 0:
            validator._add(CATEGORY_RANGE, GAMMA_ZERO_MESSAGE)
        validator.check_initial_conditions(
            cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"], "R0": cfg["R0"]}
        )
        validator.check_time(cfg["days"], cfg["dt"])
        validator.raise_if_invalid("SIR")

        super().__init__("SIR", cfg["days"])
        self.config = cfg
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.initial_recovered = cfg["R0"]
        self.dt = float(cfg["dt"])
        self.basic_reproduction_number = basic_reproduction_number(self.beta, self.gamma)

    def _derivatives(self, t: float, y) -> list:
        """Right-hand side of the SIR equations."""
        susceptible, infectious, _recovered = y
        new_infections = self.beta * susceptible * infectious / self.N
        recoveries = self.gamma * infectious
        return [-new_infections, new_infections - recoveries, recoveries]

    def run_simulation(self) -> dict:
        """Simulate the model.

        Returns
        -------
        dict
            ``"S"``, ``"I"`` and ``"R"``: arrays with one value per day.
        """
        states = euler_daily(
            self._derivatives,
            [self.S0, self.I0, self.initial_recovered],
            self.simulation_days,
            self.dt,
        )
        return {"S": states[:, 0], "I": states[:, 1], "R": states[:, 2]}
