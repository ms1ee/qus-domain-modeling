"""Seven-transition SEIR model with susceptible/exposed isolation and hospital
treatment.

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised), R.

Core transitions (seven):
    1. S  -> E   beta*S*I/N         (infection)
    2. E  -> I   sigma*E            (onset of infectiousness)
    3. I  -> R   gamma*I            (recovery)
    4. S  -> Sq  q*S                (susceptible isolation)
    5. E  -> Eq  q*E                (exposed isolation)
    6. I  -> H   deltaI*I           (hospitalisation)
    7. H  -> R   gammaI*H           (recovery in hospital)

Optional release/clearance transitions (disabled when the rate is 0):
    lambda_val: Sq -> S   (release of isolated susceptibles)
    alpha:      Eq -> E   (release of isolated exposed)
    deltaH:     Eq -> R   (clearance of isolated exposed)
"""

import numpy as np

from models.common import (check_population, integrate_rk4,
                           require_nonnegative, require_positive,
                           validate_time_settings)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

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
    "alpha": 0.0,
    "S0": None,       # None -> N - (other initial compartments)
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
    """SEIR model extended with isolation and hospitalisation states."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.sigma = require_nonnegative("sigma", cfg["sigma"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.q = require_nonnegative("q", cfg["q"])
        self.deltaI = require_nonnegative("deltaI", cfg["deltaI"])
        self.gammaI = require_nonnegative("gammaI", cfg["gammaI"])
        self.lambda_val = require_nonnegative("lambda_val", cfg["lambda_val"])
        self.deltaH = require_nonnegative("deltaH", cfg["deltaH"])
        self.alpha = require_nonnegative("alpha", cfg["alpha"])

        self.E0 = require_nonnegative("E0", cfg["E0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.Sq0 = require_nonnegative("Sq0", cfg["Sq0"])
        self.Eq0 = require_nonnegative("Eq0", cfg["Eq0"])
        self.H0 = require_nonnegative("H0", cfg["H0"])
        self.R0 = require_nonnegative("R0", cfg["R0"])
        others = self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - others
        self.S0 = require_nonnegative("S0", s0)
        check_population(self.N, {
            "S": self.S0, "E": self.E0, "I": self.I0, "Sq": self.Sq0,
            "Eq": self.Eq0, "H": self.H0, "R": self.R0,
        })
        self.days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])

        self.time = None
        for name in STATE_NAMES:
            setattr(self, name, None)

    def _initial_state(self):
        return [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0,
                self.R0]

    def _derivative(self, y):
        """Right-hand side of the seven-compartment system."""
        s, e, i, sq, eq, h, r = y
        n = self.N
        f_infection = self.beta * s * i / n      # S -> E
        f_onset = self.sigma * e                 # E -> I
        f_recovery = self.gamma * i              # I -> R
        f_iso_s = self.q * s                     # S -> Sq
        f_iso_e = self.q * e                     # E -> Eq
        f_hosp = self.deltaI * i                 # I -> H
        f_hosp_rec = self.gammaI * h             # H -> R
        f_release_sq = self.lambda_val * sq      # Sq -> S
        f_release_eq = self.alpha * eq           # Eq -> E
        f_clear_eq = self.deltaH * eq            # Eq -> R

        ds = -f_infection - f_iso_s + f_release_sq
        de = f_infection - f_onset - f_iso_e + f_release_eq
        di = f_onset - f_recovery - f_hosp
        dsq = f_iso_s - f_release_sq
        deq = f_iso_e - f_release_eq - f_clear_eq
        dh = f_hosp - f_hosp_rec
        dr = f_recovery + f_hosp_rec + f_clear_eq
        return np.array([ds, de, di, dsq, deq, dh, dr])

    def solve_ode(self):
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R.

        Also returns a dictionary with the same arrays plus "time".
        """
        trajectory = integrate_rk4(self._derivative, self._initial_state(),
                                   self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        for idx, name in enumerate(STATE_NAMES):
            setattr(self, name, trajectory[:, idx].copy())
        result = {"time": self.time}
        for name in STATE_NAMES:
            result[name] = getattr(self, name)
        return result
