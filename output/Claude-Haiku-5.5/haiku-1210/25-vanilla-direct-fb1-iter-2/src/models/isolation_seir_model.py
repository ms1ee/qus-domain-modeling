"""Improved SEIR model with isolation mechanisms (seven compartments).

Compartments: S, E, I, Sq (susceptible in isolation), Eq (exposed in isolation),
H (hospitalised), R (removed).

Transitions and rates:
    S  -> E   : beta * S * I / N         (infection)
    S  -> Sq  : q * S                    (isolation of susceptibles)
    Sq -> S   : lambda_val * Sq          (release from isolation)
    E  -> I   : sigma * E                (onset of infectiousness)
    E  -> Eq  : alpha * E                (isolation of exposed)
    Eq -> R   : gamma * Eq               (recovery of isolated exposed)
    I  -> H   : deltaI * I               (hospitalisation)
    I  -> R   : gammaI * I               (recovery of infectious individuals)
    H  -> R   : deltaH * H               (recovery in hospital)

A rate of 0 disables the corresponding transition (e.g. q = 0 gives the
no-isolation baseline).
"""

import numpy as np

from models.numerics import integrate_rk4
from validation import (
    require_rate,
    validate_initial_conditions,
    validate_population,
    validate_time_parameters,
)

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
STATE_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")

DEFAULT_ISOLATION_CONFIG = {
    "N": 1000000,
    "beta": 0.25,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": 999890,
    "E0": 100,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


class IsolationSEIRModel:
    """Seven-compartment SEIR model with isolation and hospital treatment."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_ISOLATION_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg
        self.N = cfg["N"]
        for key in RATE_KEYS:
            setattr(self, key, cfg[key])
        for key in STATE_KEYS:
            setattr(self, key, cfg[key])
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self._validate()

    def _validate(self):
        """Validate population, rates, initial conditions and time settings."""
        self.N = validate_population(self.N)
        for key in RATE_KEYS:
            setattr(self, key, require_rate(key, getattr(self, key)))
        validate_initial_conditions(
            self.N, {key: getattr(self, key) for key in STATE_KEYS}
        )
        self.days, self.dt = validate_time_parameters(self.days, self.dt)

    def _derivatives(self, y):
        """Right-hand side of the seven-compartment system."""
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N
        dS = -infection - self.q * S + self.lambda_val * Sq
        dE = infection - (self.sigma + self.alpha) * E
        dI = self.sigma * E - (self.deltaI + self.gammaI) * I
        dSq = self.q * S - self.lambda_val * Sq
        dEq = self.alpha * E - self.gamma * Eq
        dH = self.deltaI * I - self.deltaH * H
        dR = self.gammaI * I + self.deltaH * H + self.gamma * Eq
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self):
        """Integrate the system; sets attributes S, E, I, Sq, Eq, H, R and time.

        Returns a dictionary with the same arrays for convenience.
        """
        self._validate()
        y0 = np.array([getattr(self, key) for key in STATE_KEYS], dtype=float)
        trajectory = integrate_rk4(self._derivatives, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = trajectory[:, 0]
        self.E = trajectory[:, 1]
        self.I = trajectory[:, 2]
        self.Sq = trajectory[:, 3]
        self.Eq = trajectory[:, 4]
        self.H = trajectory[:, 5]
        self.R = trajectory[:, 6]
        return {
            "time": self.time,
            "S": self.S,
            "E": self.E,
            "I": self.I,
            "Sq": self.Sq,
            "Eq": self.Eq,
            "H": self.H,
            "R": self.R,
        }
