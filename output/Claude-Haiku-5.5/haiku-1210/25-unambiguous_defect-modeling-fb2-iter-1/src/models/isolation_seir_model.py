"""Improved SEIR model with isolation of susceptible, exposed and infected people.

Seven compartments: S, E, I, Sq (susceptible in isolation), Eq (exposed in
isolation), H (hospitalised) and R (removed). Transitions:

* S  -> E   beta * S * I / N            (infection; isolated people do not transmit)
* S  -> Sq  q * S                       (isolation of susceptibles)
* Sq -> S   alpha * Sq                  (release from isolation)
* E  -> I   sigma * E                   (onset of infectiousness)
* E  -> Eq  lambda_val * E              (exposed isolation)
* Eq -> I   sigma * Eq                  (isolated exposed become infectious)
* Eq -> R   gamma * Eq                  (isolated exposed recover without disease)
* I  -> H   deltaI * I                  (hospitalisation)
* I  -> R   gammaI * I                  (recovery)
* H  -> R   deltaH * H                  (hospital discharge)

A rate of 0 disables the corresponding transition.
"""

import logging

import numpy as np
from scipy.integrate import solve_ivp

from models.numerics import (
    integrate_euler,
    require_non_negative,
    require_positive_finite,
    require_positive_int,
    steps_per_day,
)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.05,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.2,
    "deltaH": 0.05,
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


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation measures."""

    def __init__(self, config):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_positive_finite("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.q = require_non_negative("q", cfg["q"])
        self.deltaI = require_non_negative("deltaI", cfg["deltaI"])
        self.gammaI = require_non_negative("gammaI", cfg["gammaI"])
        self.lambda_val = require_non_negative("lambda_val", cfg["lambda_val"])
        self.deltaH = require_non_negative("deltaH", cfg["deltaH"])
        self.alpha = require_non_negative("alpha", cfg["alpha"])
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive_finite("dt", cfg["dt"])
        steps_per_day(self.dt)

        self.initial_state = np.array([
            require_non_negative("S0", cfg["S0"]),
            require_non_negative("E0", cfg["E0"]),
            require_non_negative("I0", cfg["I0"]),
            require_non_negative("Sq0", cfg["Sq0"]),
            require_non_negative("Eq0", cfg["Eq0"]),
            require_non_negative("H0", cfg["H0"]),
            require_non_negative("R0", cfg["R0"]),
        ], dtype=float)
        if self.initial_state.sum() > self.N * (1.0 + 1e-9):
            raise ValueError(
                f"initial compartments ({self.initial_state.sum()}) must not exceed N ({self.N})"
            )

        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _derivatives(self, state):
        """Right-hand side of the seven-state ODE system."""
        s, e, i, sq, eq, h, r = state
        new_infections = self.beta * s * i / self.N
        isolate_s = self.q * s
        release_s = self.alpha * sq
        lam_e = self.lambda_val * e
        return np.array([
            -new_infections - isolate_s + release_s,               # S
            new_infections - (self.sigma + lam_e) * e,             # E
            self.sigma * (e + eq) - (self.deltaI + self.gammaI) * i,  # I
            isolate_s - release_s,                                 # Sq
            lam_e - (self.sigma + self.gamma) * eq,                # Eq
            self.deltaI * i - self.deltaH * h,                     # H
            self.gammaI * i + self.deltaH * h + self.gamma * eq,   # R
        ])

    def solve_ode(self):
        """Solve the ODE system and store one value per day in the attributes.

        Sets self.time, self.S, self.E, self.I, self.Sq, self.Eq, self.H and self.R.
        Falls back to a fixed-step Euler scheme if the adaptive solver fails.
        """
        t_eval = np.arange(self.days + 1, dtype=float)
        traj = None
        try:
            sol = solve_ivp(
                lambda _t, y: self._derivatives(y),
                (0.0, float(self.days)),
                self.initial_state,
                method="LSODA",
                t_eval=t_eval,
                rtol=1e-8,
                atol=1e-10,
            )
            if sol.success and sol.y.shape[1] == t_eval.size:
                traj = sol.y.T
        except Exception as exc:  # solver failures must not crash the program
            logger.warning("LSODA solver failed (%s); using Euler fallback", exc)
        if traj is None:
            logger.warning("Using fixed-step Euler integration for the isolation model")
            traj = integrate_euler(self._derivatives, self.initial_state, self.days, self.dt)

        self.time = t_eval
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
        return self
