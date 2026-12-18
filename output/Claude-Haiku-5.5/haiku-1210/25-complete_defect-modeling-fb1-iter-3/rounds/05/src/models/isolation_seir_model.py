"""Improved SEIR model with isolation mechanisms (seven-state model).

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospitalised), R (removed).

Transitions (per day):
    S  -> E   : beta * S * I / N            (infection)
    S  -> Sq  : q * S * I                   (isolation of susceptibles)
    Sq -> S   : lambda_val * Sq             (release from isolation)
    E  -> I   : sigma * E                   (onset of infectiousness)
    E  -> Eq  : alpha * E                   (isolation of exposed)
    I  -> H   : deltaI * I                  (hospitalisation)
    I  -> R   : gammaI * I                  (recovery without hospital)
    H  -> R   : deltaH * H                  (discharge from hospital)
    Eq -> R   : gamma * Eq                  (resolution of isolated exposed)
A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models.base import (integrate_rk4, steps_per_day, validate_days,
                         validate_non_negative, validate_population,
                         validate_positive)

RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")

INITIAL_NAMES = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.1,
    "alpha": 0.05,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


class IsolationSEIRModel:
    """Seven-state SEIR model with susceptible and exposed isolation."""

    def __init__(self, config):
        user = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)
        self.N = validate_positive("N", cfg["N"])
        for name in RATE_NAMES:
            setattr(self, name, validate_non_negative(name, cfg[name]))
        if "S0" not in user:
            # Susceptibles are whatever remains of the population.
            others = sum(validate_non_negative(name, cfg[name])
                         for name in INITIAL_NAMES if name != "S0")
            cfg["S0"] = self.N - others
        initial = {name: validate_non_negative(name, cfg[name]) for name in INITIAL_NAMES}
        validate_population(self.N, initial)
        self.days = validate_days(cfg["days"])
        self.dt = float(cfg["dt"])
        steps_per_day(self.dt)  # validates dt
        self.initial_state = np.array([initial[name] for name in INITIAL_NAMES], dtype=float)
        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _derivatives(self, y):
        """Right-hand side of the seven-state system."""
        s_val, e_val, i_val, sq_val, eq_val, h_val, r_val = y
        infection = self.beta * s_val * i_val / self.N
        isolate_s = self.q * s_val * i_val
        release_sq = self.lambda_val * sq_val
        onset = self.sigma * e_val
        isolate_e = self.alpha * e_val
        hospitalise = self.deltaI * i_val
        recover_i = self.gammaI * i_val
        discharge_h = self.deltaH * h_val
        recover_eq = self.gamma * eq_val
        return np.array([
            -infection - isolate_s + release_sq,                 # S
            infection - onset - isolate_e,                       # E
            onset - hospitalise - recover_i,                     # I
            isolate_s - release_sq,                              # Sq
            isolate_e - recover_eq,                              # Eq
            hospitalise - discharge_h,                           # H
            recover_i + discharge_h + recover_eq,                # R
        ], dtype=float)

    def solve_ode(self):
        """Integrate the system and set the state arrays as attributes.

        Sets S, E, I, Sq, Eq, H, R (numpy arrays, one value per day) and time.
        """
        states = integrate_rk4(self._derivatives, self.initial_state, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = states[:, 0].copy()
        self.E = states[:, 1].copy()
        self.I = states[:, 2].copy()
        self.Sq = states[:, 3].copy()
        self.Eq = states[:, 4].copy()
        self.H = states[:, 5].copy()
        self.R = states[:, 6].copy()
