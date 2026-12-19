"""Susceptible-Infectious-Recovered (SIR) model with explicit boundary-condition handling."""
from __future__ import annotations

import logging

import numpy as np

from models.base import Model, merge_config, rk4_integrate
from validation import validate_or_raise

logger = logging.getLogger(__name__)


class SIRModel(Model):
    """SIR model with transmission rate beta and recovery rate gamma.

    Config keys: N, beta, gamma, S0, I0, R0 (initial recovered count), days, dt.

    Boundary conditions:
      * gamma = 0 is valid: the model reduces exactly to the SI model, so the
        recovered compartment stays at its initial value and the basic
        reproduction number is infinite.
      * beta = 0 is valid: no transmission, the infected compartment only recovers.
      * Negative rates, abnormal populations/initial conditions and invalid time
        parameters raise ValueError with specific messages, both at construction
        and again when run_simulation() is called.
    """

    DEFAULTS = {
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
        "S0": 9999,
        "I0": 1,
        "R0": 0,
        "days": 100,
        "dt": 0.1,
    }

    def __init__(self, config=None) -> None:
        cfg = merge_config(self.DEFAULTS, config, derived_from=["I0", "R0"])
        validate_or_raise("SIR", cfg)
        super().__init__("SIR", cfg["days"], cfg["dt"])
        self.N = int(round(cfg["N"]))
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        if self.gamma == 0:
            logger.warning("gamma = 0: SIR reduces to the SI model (no recovery); "
                           "basic reproduction number is infinite")

    @property
    def reduces_to_si(self) -> bool:
        """True when gamma = 0, i.e. the model is the SI model."""
        return self.gamma == 0

    @property
    def basic_reproduction_number(self) -> float:
        """R0 = beta / gamma; infinite when gamma = 0 (no division by zero)."""
        if self.gamma == 0:
            return float("inf")
        return self.beta / self.gamma

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        S, I, _ = y
        new_infections = self.beta * S * I / self.N
        recoveries = self.gamma * I
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def _revalidate(self) -> None:
        """Re-check the current parameters so that mutated attributes are caught."""
        current = {
            "N": self.N, "beta": self.beta, "gamma": self.gamma,
            "S0": self.S0, "I0": self.I0, "R0": self.R0,
            "days": self.days, "dt": self.dt,
        }
        validate_or_raise("SIR", current)

    def run_simulation(self) -> dict:
        """Integrate the model; returns arrays S, I, R (one value per day) and time."""
        self._revalidate()
        if self.reduces_to_si:
            # Exact SI limit: no recovery, so R is constant at its initial value.
            states = rk4_integrate(self._derivative, [self.S0, self.I0, self.R0],
                                   self.days, self.dt)
            states[:, 2] = self.R0
        else:
            states = rk4_integrate(self._derivative, [self.S0, self.I0, self.R0],
                                   self.days, self.dt)
        if not np.all(np.isfinite(states)):
            raise RuntimeError("SIR simulation produced non-finite values")
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": states[:, 0].copy(),
            "I": states[:, 1].copy(),
            "R": states[:, 2].copy(),
        }
