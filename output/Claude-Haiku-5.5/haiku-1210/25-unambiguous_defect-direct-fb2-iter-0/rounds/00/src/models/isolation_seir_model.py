"""Seven-state SEIR model with isolation of susceptible and exposed people.

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised) and R.

Transitions:
    S  -> E   beta*S*I/N          infection
    E  -> I   sigma*E             end of incubation
    I  -> R   gamma*I             natural recovery
    S  -> Sq  q*S*I               isolation of susceptibles
    I  -> H   deltaI*I            hospitalisation
    H  -> R   gammaI*H            recovery in hospital
    Sq -> S   alpha*Sq            release from isolation
    E  -> Eq  lambda_val*E        isolation of exposed (0 disables)
    Eq -> R   deltaH*Eq           release of isolated exposed (0 disables)
"""

import numpy as np

from models.base import (integrate_rk4, require_nonnegative,
                         require_positive, require_time_settings)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.0,
    "deltaH": 0.0,
    "alpha": 0.02,
    "S0": 9980,
    "E0": 10,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}


class IsolationSEIRModel:
    """SEIR model with isolation compartments and hospital treatment."""

    STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config is not None:
            cfg.update(config)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.q = require_nonnegative("q", cfg["q"])
        self.deltaI = require_nonnegative("deltaI", cfg["deltaI"])
        self.gammaI = require_nonnegative("gammaI", cfg["gammaI"])
        self.lambda_val = require_nonnegative("lambda_val",
                                              cfg["lambda_val"])
        self.deltaH = require_nonnegative("deltaH", cfg["deltaH"])
        self.alpha = require_nonnegative("alpha", cfg["alpha"])
        self.initial_state = np.array([
            require_nonnegative(name, cfg[name])
            for name in ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")
        ], dtype=float)
        if abs(self.initial_state.sum() - self.N) > 1e-6 * self.N:
            raise ValueError("initial compartments must sum to N")
        self.days, self.dt = require_time_settings(cfg["days"], cfg["dt"])
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _derivative(self, t, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        isolate_s = self.q * s * i
        incubation = self.sigma * e
        isolate_e = self.lambda_val * e
        recover_i = self.gamma * i
        hospitalise = self.deltaI * i
        recover_h = self.gammaI * h
        release_sq = self.alpha * sq
        release_eq = self.deltaH * eq
        return np.array([
            -infection - isolate_s + release_sq,
            infection - incubation - isolate_e,
            incubation - recover_i - hospitalise,
            isolate_s - release_sq,
            isolate_e - release_eq,
            hospitalise - recover_h,
            recover_i + recover_h + release_eq,
        ])

    def solve_ode(self):
        """Integrate the system and store one array per state.

        Sets attributes S, E, I, Sq, Eq, H, R and time.
        """
        traj = integrate_rk4(self._derivative, self.initial_state,
                             self.days, self.dt)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
        self.time = np.arange(self.days + 1, dtype=float)

    def get_results(self):
        """Return the solved arrays as a dict; solve_ode() must run first."""
        if self.S is None:
            raise RuntimeError("call solve_ode() before get_results()")
        return {name: getattr(self, name) for name in self.STATE_NAMES} | {
            "time": self.time}
