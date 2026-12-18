"""Improved SEIR model with isolation measures (seven compartments).

Compartments: S, E, I, Sq (isolated susceptibles), Eq (isolated exposed),
H (hospitalised infectious), R (removed).

Transitions and rates:
    S  -> E   : beta * S * I / N
    S  -> Sq  : q * S                       (susceptible isolation)
    Sq -> S   : lambda_val * Sq             (release from isolation)
    E  -> I   : sigma * E
    E  -> Eq  : alpha * E                   (exposed isolation)
    Eq -> I   : sigma * Eq
    Eq -> R   : gamma * Eq                  (isolated exposed cleared)
    I  -> H   : deltaI * I                  (hospitalisation)
    I  -> R   : gammaI * I                  (recovery without hospital)
    H  -> R   : deltaH * H                  (discharge)
A rate of zero disables the corresponding transition.
"""

import numpy as np

from models.integrator import integrate_rk4
from validators import (
    check_time_step,
    require_non_negative,
    require_positive,
    require_positive_int,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.1,
    "deltaH": 0.05,
    "alpha": 0.1,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """SEIR model extended with susceptible and exposed isolation and hospital care."""

    def __init__(self, config=None):
        user = dict(config or {})
        self.config = dict(DEFAULT_CONFIG)
        self.config.update(user)
        cfg = self.config
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.q = require_non_negative("q", cfg["q"])
        self.deltaI = require_non_negative("deltaI", cfg["deltaI"])
        self.gammaI = require_non_negative("gammaI", cfg["gammaI"])
        self.lambda_val = require_non_negative("lambda_val", cfg["lambda_val"])
        self.deltaH = require_non_negative("deltaH", cfg["deltaH"])
        self.alpha = require_non_negative("alpha", cfg["alpha"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.Sq0 = require_non_negative("Sq0", cfg["Sq0"])
        self.Eq0 = require_non_negative("Eq0", cfg["Eq0"])
        self.H0 = require_non_negative("H0", cfg["H0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        if user.get("S0") is None:
            self.S0 = self.N - (self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0)
        else:
            self.S0 = require_non_negative("S0", user["S0"])
        self.days = require_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        total = self.S0 + self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0
        if total > self.N * (1 + 1e-9):
            raise ValueError("initial compartments must not exceed the total population N")
        # Result attributes, filled by solve_ode().
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _derivatives(self, y):
        """Right-hand side of the seven-compartment system (order: STATE_NAMES)."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        isolate_s = self.q * s
        release_s = self.lambda_val * sq
        expose_iso = self.alpha * e
        develop_e = self.sigma * e
        develop_eq = self.sigma * eq
        recover_eq = self.gamma * eq
        hospitalise = self.deltaI * i
        recover_i = self.gammaI * i
        discharge = self.deltaH * h

        d_s = -infection - isolate_s + release_s
        d_e = infection - develop_e - expose_iso
        d_i = develop_e + develop_eq - hospitalise - recover_i
        d_sq = isolate_s - release_s
        d_eq = expose_iso - develop_eq - recover_eq
        d_h = hospitalise - discharge
        d_r = recover_i + recover_eq + discharge
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Integrate the system; sets S, E, I, Sq, Eq, H, R and time attributes."""
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        traj = integrate_rk4(self._derivatives, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
        return self.as_dict()

    def as_dict(self):
        """Return the last solution as a dictionary of arrays."""
        if self.time is None:
            raise RuntimeError("solve_ode() must be called first")
        return {
            "time": self.time, "S": self.S, "E": self.E, "I": self.I,
            "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R,
        }
