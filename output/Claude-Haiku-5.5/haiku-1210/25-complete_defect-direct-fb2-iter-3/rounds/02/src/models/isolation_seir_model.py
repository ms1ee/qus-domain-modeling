"""Seven-compartment SEIR model with isolation and hospital treatment.

Compartments: S, E, I, Sq (isolated susceptibles), Eq (isolated exposed),
H (hospitalised) and R (removed). Transitions (rate, per day):

    S  -> E   beta * S * I / N   (infection)
    S  -> Sq  q * S              (isolation of susceptibles)
    Sq -> S   lambda_val * Sq    (release of isolated susceptibles)
    E  -> I   sigma * E          (end of incubation)
    E  -> Eq  alpha * E          (isolation of exposed individuals)
    I  -> R   gamma * I          (recovery without hospitalisation)
    I  -> H   deltaI * I         (hospitalisation)
    H  -> R   gammaI * H         (recovery in hospital)
    Eq -> R   deltaH * Eq        (exit from isolation of exposed individuals)

A rate of zero disables the corresponding transition.
"""

import numpy as np

from models.ode_solver import integrate
from validation import (check_population_sum, require_non_negative,
                        require_positive, require_positive_int)

STATES = ("S", "E", "I", "Sq", "Eq", "H", "R")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.1,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

_RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")
_INITIAL_KEYS = ("E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """SEIR model extended with isolation and hospitalisation states."""

    def __init__(self, config):
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        self.N = require_positive("N", cfg["N"])
        for key in _RATE_KEYS:
            setattr(self, key, require_non_negative(key, cfg[key]))
        for key in _INITIAL_KEYS:
            setattr(self, key, require_non_negative(key, cfg[key]))
        if "S0" in user:
            self.S0 = require_non_negative("S0", user["S0"])
        else:
            self.S0 = require_non_negative(
                "S0", self.N - self.E0 - self.I0 - self.Sq0
                - self.Eq0 - self.H0 - self.R0)
        parts = {"S0": self.S0}
        parts.update({k: getattr(self, k) for k in _INITIAL_KEYS})
        check_population_sum(self.N, parts)
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        # Attributes set by solve_ode().
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None
        self.time = None

    def _rhs(self, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        f_inf = self.beta * s * i / self.N
        f_iso_s = self.q * s
        f_rel_s = self.lambda_val * sq
        f_sig = self.sigma * e
        f_iso_e = self.alpha * e
        f_rec = self.gamma * i
        f_hosp = self.deltaI * i
        f_hrec = self.gammaI * h
        f_erec = self.deltaH * eq
        return np.array([
            -f_inf - f_iso_s + f_rel_s,          # S
            f_inf - f_sig - f_iso_e,              # E
            f_sig - f_rec - f_hosp,               # I
            f_iso_s - f_rel_s,                    # Sq
            f_iso_e - f_erec,                     # Eq
            f_hosp - f_hrec,                      # H
            f_rec + f_hrec + f_erec,              # R
        ])

    def solve_ode(self):
        """Integrate the model and store one array per state (one value/day)."""
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        y = integrate(self._rhs, y0, self.days, self.dt)
        self.S = y[:, 0].copy()
        self.E = y[:, 1].copy()
        self.I = y[:, 2].copy()
        self.Sq = y[:, 3].copy()
        self.Eq = y[:, 4].copy()
        self.H = y[:, 5].copy()
        self.R = y[:, 6].copy()
        self.time = np.arange(self.days + 1, dtype=float)
        return self.get_results()

    def get_results(self):
        """Return the solved state arrays as a dictionary (solve first)."""
        if self.S is None:
            raise RuntimeError("call solve_ode() before reading results")
        return {name: getattr(self, name).copy()
                for name in STATES + ("time",)}
