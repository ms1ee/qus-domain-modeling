"""Seven-state SEIR model with susceptible, exposed and hospital isolation."""

from __future__ import annotations

import numpy as np

from config import DEFAULT_ISOLATION_CONFIG, merge_config
from models.numerics import rk4_integrate
from validation import (
    check_conservation,
    check_days,
    check_initial_conditions,
    check_non_negative,
    check_positive,
)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

RATE_KEYS = (
    "beta",
    "sigma",
    "gamma",
    "q",
    "deltaI",
    "gammaI",
    "lambda_val",
    "deltaH",
    "alpha",
)

INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """SEIR model extended with isolation compartments.

    States: S (susceptible), E (exposed), I (infectious), Sq (isolated susceptible),
    Eq (isolated exposed), H (hospitalised), R (removed).

    Transitions (rate constants from the config):
        S  -> E   beta * S * I / N       (infection; isolated compartments are not infectious)
        S  -> Sq  q * S                  (susceptible isolation)
        Sq -> S   lambda_val * Sq        (release from susceptible isolation)
        E  -> I   sigma * E              (progression)
        E  -> Eq  alpha * E              (exposed isolation)
        Eq -> I   sigma * Eq             (progression while isolated)
        Eq -> R   gamma * Eq             (clearance of isolated exposed)
        I  -> H   deltaI * I             (hospitalisation)
        I  -> R   gammaI * I             (recovery)
        H  -> R   deltaH * H             (discharge from hospital)

    A rate of 0 disables the corresponding transition.
    """

    def __init__(self, config: dict | None = None):
        user_config = config if config is not None else {}
        cfg = merge_config(DEFAULT_ISOLATION_CONFIG, config)
        if "S0" not in user_config:
            cfg["S0"] = cfg["N"] - sum(cfg[key] for key in INITIAL_KEYS if key != "S0")
        self.config = cfg
        for key, value in cfg.items():
            setattr(self, key, value)
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self._validate()

    def _validate(self) -> None:
        """Check parameter validity; raises ValueError on problems."""
        self.N = check_positive("N", self.N)
        for key in RATE_KEYS:
            setattr(self, key, check_non_negative(key, getattr(self, key)))
        for key in INITIAL_KEYS:
            setattr(self, key, check_non_negative(key, getattr(self, key)))
        self.days = check_days(self.days)
        self.dt = check_positive("dt", self.dt)
        check_initial_conditions(self.N, {key: getattr(self, key) for key in INITIAL_KEYS})

    def _derivatives(self, state: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, _ = state
        infection = self.beta * s * i / self.N
        s_to_sq = self.q * s
        sq_to_s = self.lambda_val * sq
        e_to_i = self.sigma * e
        e_to_eq = self.alpha * e
        eq_to_i = self.sigma * eq
        eq_to_r = self.gamma * eq
        i_to_h = self.deltaI * i
        i_to_r = self.gammaI * i
        h_to_r = self.deltaH * h

        d_s = -infection - s_to_sq + sq_to_s
        d_e = infection - e_to_i - e_to_eq
        d_i = e_to_i + eq_to_i - i_to_h - i_to_r
        d_sq = s_to_sq - sq_to_s
        d_eq = e_to_eq - eq_to_i - eq_to_r
        d_h = i_to_h - h_to_r
        d_r = eq_to_r + i_to_r + h_to_r
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self) -> None:
        """Integrate the system and store daily arrays in the attributes S, E, I, Sq, Eq, H, R.

        Also sets ``time`` to the day index array.
        """
        self._validate()
        y0 = [getattr(self, key) for key in INITIAL_KEYS]
        trajectory = rk4_integrate(self._derivatives, y0, self.days, self.dt)
        check_conservation("IsolationSEIR", trajectory, float(sum(y0)))
        columns = [trajectory[:, k].copy() for k in range(len(STATE_NAMES))]
        (self.S, self.E, self.I, self.Sq, self.Eq, self.H, self.R) = columns
        self.time = np.arange(self.days + 1, dtype=float)

    def as_dict(self) -> dict:
        """Return the solved trajectories as a dictionary (call solve_ode first)."""
        if self.S is None:
            raise RuntimeError("call solve_ode() before as_dict()")
        return {
            "time": self.time,
            "S": self.S,
            "E": self.E,
            "I": self.I,
            "Sq": self.Sq,
            "Eq": self.Eq,
            "H": self.H,
            "R": self.R,
        }
