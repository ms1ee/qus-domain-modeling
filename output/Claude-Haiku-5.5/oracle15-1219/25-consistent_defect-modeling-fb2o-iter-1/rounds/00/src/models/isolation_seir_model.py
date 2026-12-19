"""Seven-state SEIR model with isolation and hospitalization.

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospitalized), R (recovered).

Flows (rate in brackets):
    S  -> E   beta * S * I / N
    E  -> I   sigma * E
    I  -> R   gamma * I            (recovery outside hospital)
    S  -> Sq  q * S                (isolation of susceptibles)
    Sq -> S   lambda_val * Sq      (release from isolation)
    E  -> Eq  alpha * E            (isolation of exposed individuals)
    I  -> H   deltaI * I           (hospitalization)
    H  -> R   gammaI * H           (recovery in hospital)
    Eq -> H   deltaH * Eq          (isolated exposed who are admitted)

A rate of 0 disables the corresponding flow. The total population is conserved.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import numpy as np

from models.base import Model, merge_config
from models.ode_utils import integrate_daily
from models.validation import ParameterValidator

logger = logging.getLogger(__name__)

ISOLATION_DEFAULTS: Dict[str, Any] = {
    "N": 58_500_000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.02,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": None,
    "E0": 100,
    "I0": 50,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

_RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
_COMPARTMENTS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel(Model):
    """SEIR model extended with quarantine (isolation) and hospital compartments."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = merge_config(ISOLATION_DEFAULTS, config)
        validator = ParameterValidator()
        validator.check_population("N", cfg["N"])
        if cfg.get("S0") is None:
            try:
                cfg["S0"] = cfg["N"] - sum(
                    cfg[name] for name in _COMPARTMENTS if name != "S0"
                )
            except TypeError:
                cfg["S0"] = None
        for name in _RATE_NAMES:
            validator.check_rate(name, cfg[name])
        validator.check_initial_conditions(
            cfg["N"], {name: cfg[name] for name in _COMPARTMENTS}
        )
        validator.check_time(cfg["days"], cfg["dt"])
        validator.raise_if_invalid("isolation SEIR")

        super().__init__("Isolation SEIR", cfg["days"])
        self.config = cfg
        self.N = cfg["N"]
        for name in _RATE_NAMES:
            setattr(self, name, float(cfg[name]))
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.Sq0 = cfg["Sq0"]
        self.Eq0 = cfg["Eq0"]
        self.H0 = cfg["H0"]
        self.R0 = cfg["R0"]
        self.dt = float(cfg["dt"])

        # Result arrays, filled by solve_ode().
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None
        self.time = None

    def _derivatives(self, t: float, y) -> list:
        """Right-hand side of the seven-state system."""
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N
        progression = self.sigma * E
        recovery_outside = self.gamma * I
        isolate_susceptible = self.q * S
        release = self.lambda_val * Sq
        isolate_exposed = self.alpha * E
        hospitalize = self.deltaI * I
        recover_hospital = self.gammaI * H
        admit_isolated = self.deltaH * Eq

        dS = -infection - isolate_susceptible + release
        dE = infection - progression - isolate_exposed
        dI = progression - recovery_outside - hospitalize
        dSq = isolate_susceptible - release
        dEq = isolate_exposed - admit_isolated
        dH = hospitalize + admit_isolated - recover_hospital
        dR = recovery_outside + recover_hospital
        return [dS, dE, dI, dSq, dEq, dH, dR]

    def solve_ode(self) -> dict:
        """Integrate the system and store one value per day in the attributes.

        Sets ``S, E, I, Sq, Eq, H, R`` (numpy arrays) and ``time``.
        Also checks population conservation and logs a warning on violation.

        Returns
        -------
        dict
            The same arrays keyed by state name.
        """
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        states = integrate_daily(self._derivatives, y0, self.simulation_days, self.dt)
        self.S, self.E, self.I, self.Sq, self.Eq, self.H, self.R = (
            states[:, k] for k in range(7)
        )
        self.time = np.arange(self.simulation_days + 1, dtype=float)
        self._check_conservation()
        return {
            "S": self.S, "E": self.E, "I": self.I, "Sq": self.Sq,
            "Eq": self.Eq, "H": self.H, "R": self.R, "time": self.time,
        }

    def _check_conservation(self) -> None:
        """Result consistency check: the total population must stay constant."""
        total = self.S + self.E + self.I + self.Sq + self.Eq + self.H + self.R
        max_dev = float(np.max(np.abs(total - self.N))) / float(self.N)
        if max_dev > 1e-6:
            logger.warning(
                "Isolation SEIR: population not conserved (relative deviation %.3g)",
                max_dev,
            )
