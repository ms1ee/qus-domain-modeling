"""Seven-state SEIR model with isolation mechanisms.

States: S (susceptible), E (exposed), I (infectious), R (recovered),
Sq (isolated susceptible), Eq (isolated exposed), H (hospitalised).

Transitions (rates per day):
    S  -> E   beta * S * I / N     infection
    S  -> Sq  q * S * I            isolation of susceptibles (driven by infectious count)
    Sq -> S   lambda_val * Sq      release from isolation
    E  -> I   sigma * E            progression to infectiousness
    E  -> Eq  q * E * I            isolation of exposed individuals
    Eq -> E   gamma * Eq           release of isolated exposed individuals
    Eq -> I   alpha * Eq           isolated exposed becoming infectious under observation
    I  -> H   deltaI * I           hospitalisation
    I  -> R   gammaI * I           recovery
    H  -> R   deltaH * H           discharge from hospital

Setting a rate to 0 disables the corresponding transition (for example
q = 0 gives the model without isolation).
"""

from __future__ import annotations

import logging

import numpy as np

from config import ISOLATION_SEIR_DEFAULTS
from models.base import (
    check_population_sum,
    merge_config,
    require_non_negative,
    require_positive,
    rk4_integrate,
    validate_time_settings,
)

logger = logging.getLogger(__name__)

STATE_ORDER = ("S", "E", "I", "R", "Sq", "Eq", "H")


class IsolationSEIRModel:
    """SEIR model extended with isolated susceptible, isolated exposed and hospital states."""

    def __init__(self, config):
        cfg = merge_config(ISOLATION_SEIR_DEFAULTS, config)
        self.model_name = "Isolation SEIR"
        self.model_type = "deterministic compartmental with isolation"
        self.N = require_positive("population N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.q = require_non_negative("isolation rate q", cfg["q"])
        self.deltaI = require_non_negative("deltaI", cfg["deltaI"])
        self.gammaI = require_non_negative("gammaI", cfg["gammaI"])
        self.lambda_val = require_non_negative("lambda_val", cfg["lambda_val"])
        self.deltaH = require_non_negative("deltaH", cfg["deltaH"])
        self.alpha = require_non_negative("alpha", cfg["alpha"])

        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        self.Sq0 = require_non_negative("Sq0", cfg["Sq0"])
        self.Eq0 = require_non_negative("Eq0", cfg["Eq0"])
        self.H0 = require_non_negative("H0", cfg["H0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else (
            self.N - self.E0 - self.I0 - self.R0 - self.Sq0 - self.Eq0 - self.H0
        )
        self.S0 = require_non_negative("S0", s0)
        check_population_sum(
            self.N,
            {"S": self.S0, "E": self.E0, "I": self.I0, "R": self.R0,
             "Sq": self.Sq0, "Eq": self.Eq0, "H": self.H0},
        )
        self.simulation_days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])
        self.days = self.simulation_days

        # Attributes populated by solve_ode().
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system (order: STATE_ORDER)."""
        s, e, i, r, sq, eq, h = y
        infection = self.beta * s * i / self.N
        isolate_s = self.q * s * i
        release_s = self.lambda_val * sq
        progression = self.sigma * e
        isolate_e = self.q * e * i
        release_e = self.gamma * eq
        eq_to_i = self.alpha * eq
        hospitalise = self.deltaI * i
        recover_i = self.gammaI * i
        discharge = self.deltaH * h

        ds = -infection - isolate_s + release_s
        de = infection - progression - isolate_e + release_e
        di = progression + eq_to_i - hospitalise - recover_i
        dr = recover_i + discharge
        dsq = isolate_s - release_s
        deq = isolate_e - release_e - eq_to_i
        dh = hospitalise - discharge
        return np.array([ds, de, di, dr, dsq, deq, dh])

    def solve_ode(self) -> None:
        """Integrate the system and store one value per day in the attributes
        S, E, I, Sq, Eq, H, R (and the day index in ``time``)."""
        logger.info("Running isolation SEIR model for %d days", self.days)
        y0 = [self.S0, self.E0, self.I0, self.R0, self.Sq0, self.Eq0, self.H0]
        trajectory = rk4_integrate(self._rhs, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = trajectory[:, 0].copy()
        self.E = trajectory[:, 1].copy()
        self.I = trajectory[:, 2].copy()
        self.R = trajectory[:, 3].copy()
        self.Sq = trajectory[:, 4].copy()
        self.Eq = trajectory[:, 5].copy()
        self.H = trajectory[:, 6].copy()

    def to_dict(self) -> dict:
        """Return the solved trajectories as a dictionary of arrays (call solve_ode first)."""
        if self.time is None:
            raise ValueError("call solve_ode() before requesting results")
        return {
            "time": self.time,
            "S": self.S,
            "E": self.E,
            "I": self.I,
            "R": self.R,
            "Sq": self.Sq,
            "Eq": self.Eq,
            "H": self.H,
        }
