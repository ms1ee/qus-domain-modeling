"""Seven-compartment SEIR model with isolation and hospital treatment.

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised) and R (removed / recovered).

Transitions (rates per day):

* S  -> E   : beta * S * I / N           (infection)
* S  -> Sq  : q * S * I                  (isolation of susceptibles)
* Sq -> S   : lambda_val * Sq            (release from isolation)
* E  -> I   : sigma * E                  (incubation ends)
* E  -> Eq  : q * E * I                  (isolation of exposed)
* Eq -> E   : gamma * Eq                 (release of isolated exposed)
* I  -> H   : deltaI * I                 (hospitalisation)
* I  -> R   : gammaI * I                 (recovery without hospital)
* H  -> R   : deltaH * H                 (discharge from hospital)
* R  -> S   : alpha * R                  (waning immunity)

A rate of zero disables the corresponding transition.
"""

import numpy as np

from config import ISOLATION_DEFAULTS
from models.common import integrate_daily
from validation import (merge_config, require_days, require_dt,
                        require_nonnegative, require_population_balance,
                        require_positive)


class IsolationSEIRModel:
    """Isolation SEIR model solved with fixed-step RK4."""

    STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
    RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
                  "lambda_val", "deltaH", "alpha")
    INITIAL_NAMES = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")

    def __init__(self, config=None):
        cfg = merge_config(ISOLATION_DEFAULTS, config)
        self.N = require_positive("N", cfg["N"])
        for name in self.RATE_NAMES:
            setattr(self, name, require_nonnegative(name, cfg[name]))
        initial = {}
        for name in self.INITIAL_NAMES:
            initial[name] = require_nonnegative(name, cfg[name])
        require_population_balance(self.N, initial)
        self.initial_state = np.array(
            [initial[name] for name in self.INITIAL_NAMES], dtype=float)
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        # Filled by solve_ode().
        self.time = None
        for name in self.STATE_NAMES:
            setattr(self, name, None)

    def _deriv(self, y):
        """Right-hand side of the seven-compartment system."""
        s, e, i, sq, eq, h, r = y
        n = self.N
        infection = self.beta * s * i / n
        isolate_s = self.q * s * i
        release_sq = self.lambda_val * sq
        progression = self.sigma * e
        isolate_e = self.q * e * i
        release_eq = self.gamma * eq
        hospitalise = self.deltaI * i
        recover_i = self.gammaI * i
        discharge = self.deltaH * h
        waning = self.alpha * r

        d_s = -infection - isolate_s + release_sq + waning
        d_e = infection - progression - isolate_e + release_eq
        d_i = progression - hospitalise - recover_i
        d_sq = isolate_s - release_sq
        d_eq = isolate_e - release_eq
        d_h = hospitalise - discharge
        d_r = recover_i + discharge - waning
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Solve the system and set the attributes S, E, I, Sq, Eq, H, R.

        Each attribute is a numpy array with one value per day (day 0 to
        ``days`` inclusive).  ``self.time`` holds the day numbers.
        """
        traj = integrate_daily(self._deriv, self.initial_state, self.dt,
                               self.days)
        for index, name in enumerate(self.STATE_NAMES):
            setattr(self, name, traj[:, index])
        self.time = np.arange(self.days + 1, dtype=float)

    def run_simulation(self):
        """Solve and return a dict with every state array plus ``"time"``."""
        self.solve_ode()
        result = {name: getattr(self, name) for name in self.STATE_NAMES}
        result["time"] = self.time
        return result
