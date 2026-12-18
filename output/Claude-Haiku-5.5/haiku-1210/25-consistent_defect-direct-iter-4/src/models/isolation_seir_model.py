"""Seven-state SEIR model with isolation and hospital treatment.

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised), R.

Transitions (rates are per day):
    S  -> E   beta * S * I / N          infection by infectious individuals
    S  -> Sq  q * S                     quarantine of susceptibles
    Sq -> S   alpha * Sq                release from isolation
    E  -> I   sigma * E                 onset of infectiousness
    E  -> Eq  lambda_val * E            isolation of exposed individuals
    Eq -> I   sigma * Eq                isolated exposed who become infectious
    Eq -> R   gamma * Eq                isolated exposed who clear the infection
    I  -> H   deltaI * I                hospitalisation
    I  -> R   gammaI * I                recovery of infectious individuals
    H  -> R   deltaH * H                discharge from hospital

Setting a rate to zero disables the corresponding transition.
"""

import numpy as np

from .integrator import rk4_daily
from .param_checks import (check_population, check_time_parameters,
                           require_non_negative, require_positive, to_float)

DEFAULT_CONFIG = {
    "N": 58500000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.05,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.01,
    "S0": None,   # defaults to N minus all other initial compartments
    "E0": 0,
    "I0": 41,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("E0", "I0", "Sq0", "Eq0", "H0", "R0")


def no_isolation_config(config):
    """Return a copy of ``config`` with the isolation transitions switched off."""
    cfg = dict(config)
    cfg.update({"q": 0.0, "lambda_val": 0.0, "alpha": 0.0})
    return cfg


class IsolationSEIRModel:
    """SEIR model with quarantine, hospitalisation and recovery pathways."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_positive("population N", cfg["N"])
        for key in RATE_KEYS:
            setattr(self, key, require_non_negative(f"rate {key}", cfg[key]))
        initial = {key: require_non_negative(f"initial {key}", cfg[key]) for key in INITIAL_KEYS}
        for key, value in initial.items():
            setattr(self, key, value)
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - sum(initial.values())
        self.S0 = to_float("initial susceptible S0", s0)
        check_population(self.N, {"S0": self.S0, **initial})
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])
        self.solution = None

    def _rhs(self, _time, y):
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N
        quarantine = self.q * S
        release = self.alpha * Sq
        exposed_isolation = self.lambda_val * E
        dS = -infection - quarantine + release
        dE = infection - (self.sigma + self.lambda_val) * E
        dI = self.sigma * (E + Eq) - (self.deltaI + self.gammaI) * I
        dSq = quarantine - release
        dEq = exposed_isolation - (self.sigma + self.gamma) * Eq
        dH = self.deltaI * I - self.deltaH * H
        dR = self.gammaI * I + self.deltaH * H + self.gamma * Eq
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self):
        """Integrate the model and set attributes S, E, I, Sq, Eq, H, R, time.

        Each attribute is a numpy array with one value per day (day 0 .. days).
        The same arrays are returned in a dictionary.
        """
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        traj = rk4_daily(self._rhs, y0, self.days, self.dt)
        self.solution = traj
        self.time = np.arange(self.days + 1)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
        return {"time": self.time, "S": self.S, "E": self.E, "I": self.I,
                "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R}
