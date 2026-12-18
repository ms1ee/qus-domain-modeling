"""Seven-state SEIR model with isolation (quarantine) and hospitalization.

States: S, E, I, R, Sq (isolated susceptible), Eq (isolated exposed), H (hospitalized).

Transitions:
    S  -> E   : beta * S * I / N            (infection)
    S  -> Sq  : q * S * I                   (isolation of susceptibles)
    E  -> I   : sigma * E                   (incubation ends)
    E  -> Eq  : q * E * I                   (isolation of exposed)
    I  -> R   : gamma * I                   (recovery)
    I  -> H   : deltaI * I                  (hospitalization)
    H  -> R   : gammaI * H                  (recovery in hospital)
Additional optional transitions (rate 0 disables them):
    Sq -> S   : lambda_val * Sq             (release from isolation)
    Eq -> E   : alpha * Eq                  (isolated exposed released)
    Eq -> H   : deltaH * Eq                 (isolated exposed hospitalized)
"""

import logging

import numpy as np
from scipy.integrate import solve_ivp

from models.common import (check_compartments, merge_config, require_days,
                           require_nonnegative, require_number, require_positive,
                           steps_per_day)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.6,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.0,
    "alpha": 0.1,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")


class IsolationSEIRModel:
    """SEIR model with quarantine compartments and hospitalization."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.name = "IsolationSEIR"
        self.N = require_positive("population N", cfg["N"])
        for key in RATE_KEYS:
            setattr(self, key, require_nonnegative(key, cfg[key]))
        self.E0 = require_nonnegative("E0", cfg["E0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.Sq0 = require_nonnegative("Sq0", cfg["Sq0"])
        self.Eq0 = require_nonnegative("Eq0", cfg["Eq0"])
        self.H0 = require_nonnegative("H0", cfg["H0"])
        self.R0 = require_nonnegative("R0", cfg["R0"])
        s0 = cfg.get("S0")
        if s0 is None:
            s0 = self.N - self.E0 - self.I0 - self.Sq0 - self.Eq0 - self.H0 - self.R0
        self.S0 = require_nonnegative("S0", s0)
        check_compartments(self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0,
                                    "Sq0": self.Sq0, "Eq0": self.Eq0,
                                    "H0": self.H0, "R0": self.R0})
        self.days = require_days(cfg["days"])
        self.simulationDays = self.days
        self.dt = require_number("time step dt", cfg["dt"])
        steps_per_day(self.dt)  # validates dt range
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self.solve_ode()

    def _rhs(self, _t, y):
        """Right-hand side of the seven-state ODE system (order S,E,I,R,Sq,Eq,H)."""
        s_val, e_val, i_val, r_val, sq, eq, h_val = y
        infection = self.beta * s_val * i_val / self.N
        isolate_s = self.q * s_val * i_val
        progress = self.sigma * e_val
        isolate_e = self.q * e_val * i_val
        recover = self.gamma * i_val
        hospitalize = self.deltaI * i_val
        recover_h = self.gammaI * h_val
        release_sq = self.lambda_val * sq
        release_eq = self.alpha * eq
        hosp_eq = self.deltaH * eq
        return np.array([
            -infection - isolate_s + release_sq,                # S
            infection - progress - isolate_e + release_eq,      # E
            progress - recover - hospitalize,                   # I
            recover + recover_h,                                # R
            isolate_s - release_sq,                             # Sq
            isolate_e - release_eq - hosp_eq,                   # Eq
            hospitalize + hosp_eq - recover_h,                  # H
        ])

    def solve_ode(self):
        """Integrate the model and set attributes S, E, I, Sq, Eq, H, R (one value per day)."""
        y0 = np.array([self.S0, self.E0, self.I0, self.R0, self.Sq0, self.Eq0, self.H0],
                      dtype=float)
        sol = solve_ivp(self._rhs, (0.0, float(self.days)), y0, t_eval=self.time,
                        method="LSODA", max_step=self.dt, rtol=1e-6, atol=1e-8)
        if not sol.success or sol.y.shape[1] != self.days + 1:
            raise RuntimeError(f"isolation SEIR integration failed: {sol.message}")
        y = np.clip(sol.y, 0.0, None)
        self.S, self.E, self.I, self.R, self.Sq, self.Eq, self.H = y
        logger.info("Isolation SEIR solved over %d days", self.days)
