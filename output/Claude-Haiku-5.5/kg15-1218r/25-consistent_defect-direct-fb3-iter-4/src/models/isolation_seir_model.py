"""Seven-state SEIR model with isolation measures.

States: S (susceptible), Sq (susceptible in isolation), E (exposed),
Eq (exposed in isolation), I (infectious), H (hospital treatment),
R (recovered).

Transitions (rate multiplies the source compartment):
    S  -> E   : beta * S * I / N     (infection)
    S  -> Sq  : q * S                (isolation of susceptibles)
    Sq -> S   : lambda_val * Sq      (release from isolation)
    E  -> I   : sigma * E            (incubation ends)
    E  -> Eq  : q * E                (isolation of exposed)
    Eq -> I   : alpha * Eq           (isolated exposed become infectious)
    I  -> H   : deltaI * I           (hospitalisation)
    I  -> R   : gammaI * I           (recovery without hospital)
    H  -> R   : deltaH * H           (recovery from hospital)

A rate of 0 disables the corresponding transition.
"""

import numpy as np

from .integrators import rk4_integrate
from .validation import (check_non_negative, check_population,
                         check_time_settings, merge_config, raise_on_errors)

MODEL_NAME = "Isolation SEIR model"

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.6,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": 9990,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


def validate_isolation_config(cfg):
    """Return a list of parameter error messages (empty when valid)."""
    errors = []
    for key in RATE_KEYS:
        check_non_negative(key, cfg[key], errors)
    check_population(cfg["N"], {key: cfg[key] for key in INITIAL_KEYS},
                     errors)
    check_time_settings(cfg["days"], cfg["dt"], errors)
    return errors


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation, solved with RK4."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        raise_on_errors(MODEL_NAME, validate_isolation_config(cfg))
        for key, value in cfg.items():
            setattr(self, key, value)
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.time = None
        self.S = self.Sq = self.E = self.Eq = None
        self.I = self.H = self.R = None

    def _current_config(self):
        """Return the present attribute values as a configuration dict."""
        keys = RATE_KEYS + INITIAL_KEYS + ("N", "days", "dt")
        return {key: getattr(self, key) for key in keys}

    def _deriv(self, t, y):
        """Right-hand side of the seven-state system."""
        s, sq, e, eq, i, h, r = y
        n = float(self.N)
        infection = self.beta * s * i / n
        iso_s = self.q * s
        release = self.lambda_val * sq
        progression = self.sigma * e
        iso_e = self.q * e
        iso_e_out = self.alpha * eq
        hospital = self.deltaI * i
        recover_i = self.gammaI * i
        recover_h = self.deltaH * h
        return np.array([
            -infection - iso_s + release,            # S
            iso_s - release,                         # Sq
            infection - progression - iso_e,         # E
            iso_e - iso_e_out,                       # Eq
            progression + iso_e_out - hospital - recover_i,  # I
            hospital - recover_h,                    # H
            recover_i + recover_h,                   # R
        ])

    def solve_ode(self):
        """Integrate the model and store daily arrays as attributes.

        Sets the attributes S, E, I, Sq, Eq, H, R and time (one value per day)
        and returns them in a dict.
        """
        raise_on_errors(MODEL_NAME, validate_isolation_config(
            self._current_config()))
        y0 = [self.S0, self.Sq0, self.E0, self.Eq0, self.I0, self.H0, self.R0]
        data = rk4_integrate(self._deriv, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = data[:, 0]
        self.Sq = data[:, 1]
        self.E = data[:, 2]
        self.Eq = data[:, 3]
        self.I = data[:, 4]
        self.H = data[:, 5]
        self.R = data[:, 6]
        return {"time": self.time, "S": self.S, "Sq": self.Sq, "E": self.E,
                "Eq": self.Eq, "I": self.I, "H": self.H, "R": self.R}
