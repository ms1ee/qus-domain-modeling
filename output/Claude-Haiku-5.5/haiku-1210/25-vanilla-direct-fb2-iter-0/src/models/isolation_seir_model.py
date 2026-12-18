"""Seven-state SEIR model with isolation mechanisms.

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed), H (hospitalised), R.

Transitions (rate multiplier in brackets):
    S  -> E   : beta * S * I / N
    S  -> Sq  : q * S                  (isolation of susceptibles)
    Sq -> S   : alpha * Sq             (release from isolation)
    E  -> I   : sigma * E
    E  -> Eq  : lambda_val * E         (isolation of exposed)
    Eq -> I   : sigma * Eq             (isolated exposed progress to infectious)
    Eq -> H   : deltaH * Eq            (hospitalisation of isolated exposed)
    I  -> H   : deltaI * I             (hospitalisation)
    I  -> R   : gammaI * I             (recovery without hospitalisation)
    H  -> R   : gamma * H              (recovery in hospital)

A rate of 0 disables the corresponding transition.
"""

from __future__ import annotations

import numpy as np

from common_utils import get_logger
from models._numerics import rk4_integrate
from models._validation import (
    check_initial_conditions,
    check_initial_value,
    check_population,
    check_positive,
    check_rate,
    check_time,
    merge_config,
    resolve_s0,
)
from settings import ISOLATION_DEFAULTS

logger = get_logger()

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
_RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")


class IsolationSEIRModel:
    """Isolation SEIR model solved with fixed-step RK4 over integer days."""

    def __init__(self, config=None):
        cfg = merge_config(ISOLATION_DEFAULTS, config)
        self.N = check_population(cfg["N"])
        self.params = {key: check_rate(key, cfg[key]) for key in _RATE_KEYS}
        if self.params["sigma"] == 0:
            raise ValueError("parameter error: 'sigma' must be positive (E->I progression)")

        self.E0 = check_initial_value("E0", cfg["E0"])
        self.I0 = check_initial_value("I0", cfg["I0"])
        self.Sq0 = check_initial_value("Sq0", cfg["Sq0"])
        self.Eq0 = check_initial_value("Eq0", cfg["Eq0"])
        self.H0 = check_initial_value("H0", cfg["H0"])
        self.R0 = check_initial_value("R0", cfg["R0"])
        self.S0 = resolve_s0(cfg, self.N, ["E0", "I0", "Sq0", "Eq0", "H0", "R0"], config)
        check_initial_conditions(
            self.N,
            {
                "S0": self.S0, "E0": self.E0, "I0": self.I0, "Sq0": self.Sq0,
                "Eq0": self.Eq0, "H0": self.H0, "R0": self.R0,
            },
        )
        self.days, self.dt = check_time(cfg["days"], cfg["dt"])
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self.results = None
        logger.debug("Isolation SEIR model initialised with N=%s", self.N)

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        s, e, i, sq, eq, h, r = y
        p = self.params
        infection = p["beta"] * s * i / self.N
        s_to_sq = p["q"] * s
        sq_to_s = p["alpha"] * sq
        e_to_i = p["sigma"] * e
        e_to_eq = p["lambda_val"] * e
        eq_to_i = p["sigma"] * eq
        eq_to_h = p["deltaH"] * eq
        i_to_h = p["deltaI"] * i
        i_to_r = p["gammaI"] * i
        h_to_r = p["gamma"] * h

        d_s = -infection - s_to_sq + sq_to_s
        d_e = infection - e_to_i - e_to_eq
        d_i = e_to_i + eq_to_i - i_to_h - i_to_r
        d_sq = s_to_sq - sq_to_s
        d_eq = e_to_eq - eq_to_i - eq_to_h
        d_h = i_to_h + eq_to_h - h_to_r
        d_r = i_to_r + h_to_r
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self) -> dict:
        """Solve the model; sets attributes S, E, I, Sq, Eq, H, R and time (one value per day)."""
        y0 = np.array(
            [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0], dtype=float
        )
        out = rk4_integrate(self._rhs, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S, self.E, self.I, self.Sq, self.Eq, self.H, self.R = out.T
        self.results = {
            "time": self.time, "S": self.S, "E": self.E, "I": self.I,
            "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R,
        }
        return self.results

    def mass_balance_error(self) -> float:
        """Maximum absolute deviation of the total population from N (consistency check)."""
        if self.results is None:
            raise RuntimeError("solve_ode() must be called before checking mass balance")
        total = self.S + self.E + self.I + self.Sq + self.Eq + self.H + self.R
        return float(np.max(np.abs(total - self.N)))
