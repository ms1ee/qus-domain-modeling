"""Improved SEIR model with isolation mechanisms (seven-state model).

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospitalised), R (removed).

Transitions (rate constant in brackets):
    S  -> E   infection            beta * S * I / N
    S  -> Sq  susceptible isolation q * S           [q]
    Sq -> S   release from isolation lambda_val * Sq [lambda_val]
    E  -> I   end of incubation     sigma * E       [sigma]
    E  -> Eq  exposed isolation     alpha * E       [alpha]
    Eq -> R   clearance of exposed isolation deltaH * Eq [deltaH]
    I  -> H   hospitalisation       deltaI * I      [deltaI]
    I  -> R   recovery at home      gamma * I       [gamma]
    H  -> R   hospital recovery     gammaI * H      [gammaI]
A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models.numerics import (
    merge_config,
    rk4_integrate,
    validate_non_negative,
    validate_population,
    validate_positive,
    validate_time,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.4,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.1,
    "alpha": 0.1,
    "S0": None,  # None -> N - (E0 + I0 + Sq0 + Eq0 + H0 + R0)
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """SEIR model extended with susceptible, exposed and hospital states."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = validate_positive("N", cfg["N"])
        for key in RATE_KEYS:
            setattr(self, key, validate_non_negative(key, cfg[key]))
        for key in INITIAL_KEYS:
            if key == "S0":
                continue
            if cfg[key] is None:
                raise ValueError(f"{key} must not be None")
            setattr(self, key, validate_non_negative(key, cfg[key]))
        if cfg["S0"] is None:
            cfg["S0"] = self.N - (self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0)
        self.S0 = validate_non_negative("S0", cfg["S0"])
        validate_population(self.N, {key: getattr(self, key) for key in INITIAL_KEYS})
        self.days, self.dt = validate_time(cfg["days"], cfg["dt"])
        self.config = cfg
        # Solution arrays, filled by solve_ode().
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None
        self.time = None

    def _derivative(self, y):
        """Right-hand side of the seven-state isolation model."""
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N
        quarantine_s = self.q * S
        release_s = self.lambda_val * Sq
        progression = self.sigma * E
        quarantine_e = self.alpha * E
        clearance_e = self.deltaH * Eq
        hospitalisation = self.deltaI * I
        recovery_i = self.gamma * I
        recovery_h = self.gammaI * H

        dS = -infection - quarantine_s + release_s
        dE = infection - progression - quarantine_e
        dI = progression - hospitalisation - recovery_i
        dSq = quarantine_s - release_s
        dEq = quarantine_e - clearance_e
        dH = hospitalisation - recovery_h
        dR = recovery_i + recovery_h + clearance_e
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self):
        """Integrate the model and store one value per day in the attributes
        S, E, I, Sq, Eq, H, R (and the day index in ``time``)."""
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        arr = rk4_integrate(self._derivative, y0, self.days, self.dt)
        self.S = arr[:, 0].copy()
        self.E = arr[:, 1].copy()
        self.I = arr[:, 2].copy()
        self.Sq = arr[:, 3].copy()
        self.Eq = arr[:, 4].copy()
        self.H = arr[:, 5].copy()
        self.R = arr[:, 6].copy()
        self.time = np.arange(arr.shape[0], dtype=float)
