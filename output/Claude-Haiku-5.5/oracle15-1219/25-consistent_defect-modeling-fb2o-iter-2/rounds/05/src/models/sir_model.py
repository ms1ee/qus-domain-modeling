"""Susceptible-Infectious-Recovered (SIR) model with explicit boundary-condition handling."""
from __future__ import annotations

import numpy as np

from models.base import Model, merge_config, rk4_integrate
from validation import validate_or_raise

GAMMA_ZERO_MESSAGE = (
    "gamma = 0 is rejected: the basic reproduction number R0 = beta/gamma is undefined "
    "(division by zero). Use a positive recovery rate, or use SIModel for the SI case."
)


class SIRModel(Model):
    """SIR model with transmission rate beta and recovery rate gamma.

    Config keys: N, beta, gamma, S0, I0, R0 (initial recovered count), days, dt.

    Boundary conditions:
      * gamma = 0 is rejected with a clear ValueError (R0 = beta/gamma would divide
        by zero); the SI case must be modelled with SIModel instead.
      * Negative, non-numeric, non-finite rates, abnormal populations or initial
        conditions and invalid time parameters raise ValueError with specific
        messages, both at construction and again in run_simulation().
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
        self._check_gamma(cfg["gamma"])
        super().__init__("SIR", cfg["days"], cfg["dt"])
        self.N = int(round(cfg["N"]))
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])

    @staticmethod
    def _check_gamma(gamma) -> None:
        """Reject gamma = 0 with a clear message instead of dividing by zero later."""
        if float(gamma) == 0.0:
            raise ValueError(GAMMA_ZERO_MESSAGE)

    @property
    def basic_reproduction_number(self) -> float:
        """R0 = beta / gamma (gamma is always positive for a constructed model)."""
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
        self._check_gamma(self.gamma)

    def run_simulation(self) -> dict:
        """Integrate the model; returns arrays S, I, R (one value per day) and time."""
        self._revalidate()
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
