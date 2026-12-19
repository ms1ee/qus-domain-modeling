"""Seven-compartment SEIR model with isolation and hospital treatment.

Compartments: S (susceptible), E (exposed), I (infectious), Sq (isolated
susceptible), Eq (isolated exposed), H (hospitalised), R (removed).

Transitions (rates are per day):
    S  -> E   beta * S * I / N           infection
    S  -> Sq  q * S                      susceptible isolation
    Sq -> S   deltaH * Sq                release from isolation
    E  -> I   sigma * E                  incubation ends
    E  -> Eq  lambda_val * E             exposed isolation
    Eq -> I   sigma * Eq                 isolated exposed become infectious
    Eq -> R   alpha * Eq                 clearance of isolated exposed
    I  -> H   deltaI * I                 hospitalisation
    I  -> R   gamma * I                  recovery
    H  -> R   gammaI * H                 recovery in hospital
A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models.ode_utils import (
    check_population,
    merge_config,
    require_days,
    require_dt,
    require_non_negative,
    require_positive,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 58500000,
    "beta": 0.5,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.01,
    "E0": 50,
    "I0": 50,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.5,
}

RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """SEIR model with susceptible/exposed isolation and hospital treatment."""

    def __init__(self, config=None):
        user = dict(config) if config else {}
        cfg = merge_config(DEFAULT_CONFIG, user)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        for name in RATE_NAMES:
            setattr(self, name if name != "lambda_val" else "lambda_val",
                    require_non_negative(name, cfg[name]))
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.Sq0 = require_non_negative("Sq0", cfg["Sq0"])
        self.Eq0 = require_non_negative("Eq0", cfg["Eq0"])
        self.H0 = require_non_negative("H0", cfg["H0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        if "S0" in user:
            self.S0 = require_non_negative("S0", user["S0"])
        else:
            self.S0 = self.N - (self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0)
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        check_population(
            self.N,
            {
                "S0": self.S0,
                "E0": self.E0,
                "I0": self.I0,
                "Sq0": self.Sq0,
                "Eq0": self.Eq0,
                "H0": self.H0,
                "R0": self.R0,
            },
        )
        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _deriv(self, y):
        """Right-hand side of the seven-compartment system."""
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N
        dS = -infection - self.q * S + self.deltaH * Sq
        dE = infection - (self.sigma + self.lambda_val) * E
        dI = self.sigma * (E + Eq) - (self.deltaI + self.gamma) * I
        dSq = self.q * S - self.deltaH * Sq
        dEq = self.lambda_val * E - (self.sigma + self.alpha) * Eq
        dH = self.deltaI * I - self.gammaI * H
        dR = self.gamma * I + self.gammaI * H + self.alpha * Eq
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self):
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R, time."""
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        out = rk4_integrate(self._deriv, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = out[:, 0].copy()
        self.E = out[:, 1].copy()
        self.I = out[:, 2].copy()
        self.Sq = out[:, 3].copy()
        self.Eq = out[:, 4].copy()
        self.H = out[:, 5].copy()
        self.R = out[:, 6].copy()

    def get_results(self):
        """Return the solved trajectories as a dictionary (solve_ode must run first)."""
        if self.S is None:
            self.solve_ode()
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
