"""Seven-state SEIR model with isolation and hospital treatment.

States: S, E, I, R, Sq (isolated susceptible), Eq (isolated exposed), H (hospital).

Transitions (rates per day):
    S  -> E   beta * S * I / N         (infection)
    E  -> I   sigma * E                (incubation ends)
    I  -> R   gamma * I                (recovery)
    S  -> Sq  q * S                    (susceptible isolation)
    E  -> Eq  q * E                    (exposed isolation)
    Sq -> S   lambda_val * Sq          (release of isolated susceptibles)
    Eq -> E   alpha * Eq               (release of isolated exposed)
    Eq -> H   deltaH * Eq              (isolated exposed progressing to hospital)
    I  -> H   deltaI * I               (hospitalisation)
    H  -> R   gammaI * H               (hospital recovery)

A rate of 0 disables the corresponding transition (lambda_val, deltaH, alpha
and q may all be zero).
"""

import numpy as np

from models._integrator import integrate
from models._validation import (
    check_initial_conditions,
    check_population,
    check_rate,
    check_time,
    derive_susceptible,
    raise_if_errors,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.4,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.05,
    "S0": None,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
STATE_KEYS = ("S", "E", "I", "R", "Sq", "Eq", "H")


class IsolationSEIRModel:
    """Seven-state SEIR model with quarantine/isolation compartments."""

    def __init__(self, config=None):
        user = dict(config) if config else {}
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)
        derive_susceptible(cfg, user, ["E0", "I0", "Sq0", "Eq0", "H0", "R0"])
        self.config = cfg
        self._load()
        self.validate()
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None
        self.time = None

    def _load(self):
        """Copy configuration values to attributes with the same names."""
        for key in DEFAULT_CONFIG:
            setattr(self, key, self.config[key])

    def validate(self):
        """Raise ValueError if any parameter or initial condition is invalid."""
        errors = []
        check_population(self.N, errors)
        for key in RATE_KEYS:
            check_rate(key, getattr(self, key), errors)
        check_time(self.days, self.dt, errors)
        check_initial_conditions(
            {
                "S0": self.S0, "E0": self.E0, "I0": self.I0, "Sq0": self.Sq0,
                "Eq0": self.Eq0, "H0": self.H0, "R0": self.R0,
            },
            self.N,
            errors,
        )
        raise_if_errors(errors, "IsolationSEIRModel")

    def _rhs(self, y):
        """Right-hand side of the seven-state system (order: S,E,I,R,Sq,Eq,H)."""
        S, E, I, _, Sq, Eq, H = y
        infection = self.beta * S * I / self.N
        e_to_i = self.sigma * E
        i_to_r = self.gamma * I
        s_to_sq = self.q * S
        sq_to_s = self.lambda_val * Sq
        e_to_eq = self.q * E
        eq_to_e = self.alpha * Eq
        eq_to_h = self.deltaH * Eq
        i_to_h = self.deltaI * I
        h_to_r = self.gammaI * H

        dS = -infection - s_to_sq + sq_to_s
        dE = infection - e_to_i - e_to_eq + eq_to_e
        dI = e_to_i - i_to_r - i_to_h
        dR = i_to_r + h_to_r
        dSq = s_to_sq - sq_to_s
        dEq = e_to_eq - eq_to_e - eq_to_h
        dH = i_to_h + eq_to_h - h_to_r
        return np.array([dS, dE, dI, dR, dSq, dEq, dH])

    def solve_ode(self):
        """Integrate the system and set attributes S, E, I, Sq, Eq, H, R, time.

        Returns the same values as a dictionary for convenience.
        """
        self.validate()
        y0 = np.array(
            [self.S0, self.E0, self.I0, self.R0, self.Sq0, self.Eq0, self.H0],
            dtype=float,
        )
        y = integrate(self._rhs, y0, int(self.days), float(self.dt))
        self.S, self.E, self.I, self.R = y[:, 0].copy(), y[:, 1].copy(), y[:, 2].copy(), y[:, 3].copy()
        self.Sq, self.Eq, self.H = y[:, 4].copy(), y[:, 5].copy(), y[:, 6].copy()
        self.time = np.arange(int(self.days) + 1, dtype=float)
        return {
            "time": self.time,
            "S": self.S,
            "E": self.E,
            "I": self.I,
            "R": self.R,
            "Sq": self.Sq,
            "Eq": self.Eq,
            "H": self.H,
        }
