"""SEIR model with isolation mechanisms (seven compartments).

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised), R. Transitions and rates:

    S  -> E   beta * S * I / N         (infection)
    E  -> I   sigma * E                (onset of infectiousness)
    S  -> Sq  q * S                    (susceptible isolation)
    Sq -> S   alpha * Sq               (release from isolation)
    E  -> Eq  lambda_val * E           (exposed isolation)
    Eq -> R   gamma * Eq               (isolated exposed recover)
    I  -> H   deltaI * I               (hospitalisation)
    I  -> R   gammaI * I               (recovery of infectious)
    H  -> R   deltaH * H               (hospital discharge)

A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models.base import (integrate, raise_on_errors, validate_initial,
                         validate_population, validate_rate, validate_time)

DEFAULT_CONFIG = {
    "N": 1000000,
    "beta": 0.25,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.01,
    "S0": None,
    "E0": 50,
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
COMPARTMENT_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


def validate_isolation_config(cfg):
    """Return a list of error messages for the isolation SEIR configuration."""
    errors = []
    errors += validate_population(cfg["N"])
    for key in RATE_KEYS:
        errors += validate_rate(key, cfg[key])
    errors += validate_time(cfg["days"], cfg["dt"])
    errors += validate_initial(cfg["N"], {key: cfg[key] for key in COMPARTMENT_KEYS})
    return errors


class IsolationSEIRModel:
    """SEIR model with susceptible isolation, exposed isolation and hospitalisation."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        if cfg["S0"] is None and all(isinstance(cfg[k], (int, float)) for k in
                                     COMPARTMENT_KEYS if k != "S0"):
            cfg["S0"] = cfg["N"] - sum(cfg[k] for k in COMPARTMENT_KEYS if k != "S0")
        raise_on_errors(validate_isolation_config(cfg))
        for key in DEFAULT_CONFIG:
            setattr(self, key, cfg[key])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _derivatives(self, y):
        """Right-hand side of the seven-compartment system."""
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N
        dS = -infection - self.q * S + self.alpha * Sq
        dE = infection - self.sigma * E - self.lambda_val * E
        dSq = self.q * S - self.alpha * Sq
        dEq = self.lambda_val * E - self.gamma * Eq
        dI = self.sigma * E - self.deltaI * I - self.gammaI * I
        dH = self.deltaI * I - self.deltaH * H
        dR = self.gammaI * I + self.deltaH * H + self.gamma * Eq
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self):
        """Integrate the system; sets attributes S, E, I, Sq, Eq, H, R and time."""
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        out = integrate(self._derivatives, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = out[:, 0]
        self.E = out[:, 1]
        self.I = out[:, 2]
        self.Sq = out[:, 3]
        self.Eq = out[:, 4]
        self.H = out[:, 5]
        self.R = out[:, 6]

    def as_dict(self):
        """Return the solved trajectories as a dictionary (calls solve_ode if needed)."""
        if self.S is None:
            self.solve_ode()
        return {"time": self.time, "S": self.S, "E": self.E, "I": self.I,
                "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R}
