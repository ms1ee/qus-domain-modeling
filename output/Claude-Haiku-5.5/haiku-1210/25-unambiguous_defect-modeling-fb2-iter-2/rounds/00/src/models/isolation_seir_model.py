"""SEIR model extended with isolation compartments (seven states).

States: S, E, I, R (as in SEIR) plus
    Sq  - susceptible individuals in isolation,
    Eq  - exposed individuals in isolation,
    H   - hospitalised individuals.

Transitions (rates per day):
    S  -> E   beta * S * I / N         infection
    E  -> I   sigma * E                incubation ends
    I  -> R   gamma * I                recovery
    S  -> Sq  q * S                    susceptible isolation
    Sq -> S   alpha * Sq               release from isolation
    E  -> Eq  lambda_val * E           exposed isolation
    Eq -> H   deltaH * Eq              isolated exposed individuals are hospitalised
    I  -> H   deltaI * I               hospitalisation of infectious individuals
    H  -> R   gammaI * H               recovery in hospital

Isolated compartments neither transmit nor get infected. A rate of 0
disables the corresponding transition.
"""

import numpy as np

from models.numerics import integrate_daily, merge_config, require_days, require_number

DEFAULT_CONFIG = {
    "N": 1000000,
    "beta": 0.3,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.1,
    "S0": None,       # None -> N minus the other initial compartments
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")
OTHER_NAMES = ("E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """Seven-compartment SEIR model with isolation and hospitalisation."""

    def __init__(self, config=None):
        self.config = merge_config(DEFAULT_CONFIG, config)
        for key, value in self.config.items():
            setattr(self, key, value)
        self.time = None

    def validate(self):
        """Check parameter validity and fill derived defaults.

        Raises:
            ValueError: for negative rates or inconsistent initial conditions.
        """
        self.N = require_number("N", self.N, 0, strict_min=True)
        for name in RATE_NAMES:
            setattr(self, name, require_number(name, getattr(self, name), 0))
        for name in OTHER_NAMES:
            setattr(self, name, require_number(name, getattr(self, name), 0))
        other_total = self.E0 + self.I0 + self.Sq0 + self.Eq0 + self.H0 + self.R0
        if self.S0 is None:
            self.S0 = self.N - other_total
        self.S0 = require_number("S0", self.S0, 0)
        if self.S0 + other_total > self.N * (1 + 1e-9):
            raise ValueError("initial compartments must not exceed N")
        self.days = require_days(self.days)
        self.dt = require_number("dt", self.dt, 0, strict_min=True)

    def solve_ode(self):
        """Integrate the seven-state system.

        Sets the attributes S, E, I, R, Sq, Eq, H (numpy arrays, one value
        per day from day 0 to ``days``) and ``time``.

        Raises:
            ValueError: if the parameters are invalid.
        """
        self.validate()
        N = self.N
        beta, sigma, gamma = self.beta, self.sigma, self.gamma
        q, deltaI, gammaI = self.q, self.deltaI, self.gammaI
        lam, deltaH, alpha = self.lambda_val, self.deltaH, self.alpha

        def rhs(y):
            S, E, I, R, Sq, Eq, H = y
            infection = beta * S * I / N
            dS = -infection - q * S + alpha * Sq
            dE = infection - (sigma + lam) * E
            dI = sigma * E - (gamma + deltaI) * I
            dR = gamma * I + gammaI * H
            dSq = q * S - alpha * Sq
            dEq = lam * E - deltaH * Eq
            dH = deltaI * I + deltaH * Eq - gammaI * H
            return np.array([dS, dE, dI, dR, dSq, dEq, dH])

        initial = [self.S0, self.E0, self.I0, self.R0, self.Sq0, self.Eq0, self.H0]
        traj = integrate_daily(rhs, initial, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.R = traj[:, 3].copy()
        self.Sq = traj[:, 4].copy()
        self.Eq = traj[:, 5].copy()
        self.H = traj[:, 6].copy()
