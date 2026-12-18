"""Seven-state isolation SEIR model (S, E, I, Sq, Eq, H, R).

States
------
S  susceptible            Sq susceptible in isolation
E  exposed                Eq  exposed in isolation
I  infectious             H   hospitalised
R  recovered

Transitions (rates are per day)
-------------------------------
S -> E   beta*S*I/N           (infection)
S -> Sq  q*I*S                (isolation of susceptibles, driven by infectious count)
Sq -> S  lambda_val*Sq        (release from isolation)
E -> I   sigma*E              (progression)
E -> Eq  q*I*E                (isolation of exposed)
Eq -> R  gamma*Eq             (recovery while isolated)
Eq -> I  alpha*Eq             (progression while isolated)
I -> H   deltaI*I             (hospitalisation)
I -> R   gammaI*I             (recovery)
H -> R   deltaH*H             (discharge)

Setting a rate to zero disables the corresponding transition.
"""

import numpy as np

from models.common import rk4_integrate
from validation import (
    require_days,
    require_nonnegative,
    require_population_balance,
    require_positive,
    require_time_step,
)

DEFAULT_CONFIG = {
    "N": 1000000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.05,
    "S0": 999999,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}


class IsolationSEIRModel:
    """Isolation SEIR model solved as an ODE system with RK4."""

    TRANSITION_COUNT = 10

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.sigma = require_nonnegative("sigma", cfg["sigma"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.q = require_nonnegative("q", cfg["q"])
        self.delta_I = require_nonnegative("deltaI", cfg["deltaI"])
        self.gamma_I = require_nonnegative("gammaI", cfg["gammaI"])
        self.lambda_val = require_nonnegative("lambda_val", cfg["lambda_val"])
        self.delta_H = require_nonnegative("deltaH", cfg["deltaH"])
        self.alpha = require_nonnegative("alpha", cfg["alpha"])
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        self.initial_state = np.array([
            require_nonnegative("S0", cfg["S0"]),
            require_nonnegative("E0", cfg["E0"]),
            require_nonnegative("I0", cfg["I0"]),
            require_nonnegative("Sq0", cfg["Sq0"]),
            require_nonnegative("Eq0", cfg["Eq0"]),
            require_nonnegative("H0", cfg["H0"]),
            require_nonnegative("R0", cfg["R0"]),
        ], dtype=float)
        require_population_balance(self.N, {
            "S0": self.initial_state[0], "E0": self.initial_state[1],
            "I0": self.initial_state[2], "Sq0": self.initial_state[3],
            "Eq0": self.initial_state[4], "H0": self.initial_state[5],
            "R0": self.initial_state[6]})
        self.transition_count = self.TRANSITION_COUNT
        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _deriv(self, y):
        """Right-hand side of the seven-state system."""
        S, E, I, Sq, Eq, H, _R = y
        infection = self.beta * S * I / self.N
        iso_s = self.q * I * S
        release_s = self.lambda_val * Sq
        progression = self.sigma * E
        iso_e = self.q * I * E
        recover_eq = self.gamma * Eq
        eq_to_i = self.alpha * Eq
        hospitalise = self.delta_I * I
        recover_i = self.gamma_I * I
        recover_h = self.delta_H * H
        return np.array([
            -infection - iso_s + release_s,
            infection - progression - iso_e,
            progression + eq_to_i - hospitalise - recover_i,
            iso_s - release_s,
            iso_e - recover_eq - eq_to_i,
            hospitalise - recover_h,
            recover_eq + recover_i + recover_h,
        ])

    def solve_ode(self):
        """Solve the system and set attributes S, E, I, Sq, Eq, H, R and time."""
        out = rk4_integrate(self._deriv, self.initial_state, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = out[:, 0].copy()
        self.E = out[:, 1].copy()
        self.I = out[:, 2].copy()
        self.Sq = out[:, 3].copy()
        self.Eq = out[:, 4].copy()
        self.H = out[:, 5].copy()
        self.R = out[:, 6].copy()
