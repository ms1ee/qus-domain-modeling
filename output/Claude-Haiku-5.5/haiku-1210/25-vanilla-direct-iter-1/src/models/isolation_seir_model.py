"""SEIR model with isolation mechanisms and hospital treatment (seven states).

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospitalised), R (removed).

Transitions (rates per day):
    S  -> E   beta*S*I/N         infection
    S  -> Sq  q*S                susceptible isolation
    Sq -> S   lambda_val*Sq      release from isolation
    E  -> I   sigma*E            onset of infectiousness
    E  -> Eq  alpha*E            exposed isolation
    Eq -> H   deltaH*Eq          hospital treatment of isolated exposed
    I  -> H   deltaI*I           hospitalisation
    I  -> R   gammaI*I           recovery without hospitalisation
    H  -> R   gamma*H            recovery in hospital
A rate of 0 disables the corresponding transition.
"""

import numpy as np

from .common import (
    integrate_rk4,
    require_non_negative,
    require_number,
    validate_initial_conditions,
    validate_population,
    validate_time,
)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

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
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """Seven-state SEIR model with susceptible/exposed isolation and hospitalisation."""

    def __init__(self, config=None):
        user_config = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_config)
        for key, value in cfg.items():
            setattr(self, key, value)
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self.time = None
        self.solution = None
        self.validate()

    def validate(self):
        """Validate rates, initial conditions and time parameters."""
        self.N = validate_population(self.N)
        for key in RATE_KEYS:
            setattr(self, key, require_non_negative(key, getattr(self, key)))
        initial = {key: getattr(self, key) for key in INITIAL_KEYS}
        validate_initial_conditions(self.N, initial)
        self.days, self.dt = validate_time(self.days, self.dt)

    def _deriv(self, y):
        """Right-hand side of the seven-state system; y is ordered as STATE_NAMES."""
        s, e, i, sq, eq, h, _r = y
        infection = self.beta * s * i / self.N
        ds = -infection - self.q * s + self.lambda_val * sq
        de = infection - (self.sigma + self.alpha) * e
        di = self.sigma * e - (self.deltaI + self.gammaI) * i
        dsq = self.q * s - self.lambda_val * sq
        deq = self.alpha * e - self.deltaH * eq
        dh = self.deltaI * i + self.deltaH * eq - self.gamma * h
        dr = self.gammaI * i + self.gamma * h
        return np.array([ds, de, di, dsq, deq, dh, dr])

    def solve_ode(self):
        """Integrate the model and set the attributes S, E, I, Sq, Eq, H, R (daily arrays)."""
        self.validate()
        y0 = [getattr(self, key) for key in INITIAL_KEYS]
        # INITIAL_KEYS order (S0, E0, I0, Sq0, Eq0, H0, R0) matches STATE_NAMES.
        trajectory = integrate_rk4(self._deriv, y0, self.days, self.dt)
        self.solution = trajectory
        self.time = np.arange(self.days + 1)
        self.S = trajectory[:, 0].copy()
        self.E = trajectory[:, 1].copy()
        self.I = trajectory[:, 2].copy()
        self.Sq = trajectory[:, 3].copy()
        self.Eq = trajectory[:, 4].copy()
        self.H = trajectory[:, 5].copy()
        self.R = trajectory[:, 6].copy()
        return None
