"""Seven-compartment SEIR model with susceptible isolation, exposed isolation and hospitalization."""

from __future__ import annotations

import numpy as np

from models.base import (check_initial_conditions, integrate_rk4, merge_config,
                         require_nonnegative, require_positive, validate_time_parameters)

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.25, "sigma": 0.2, "gamma": 0.1, "q": 0.000001,
    "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.01, "deltaH": 0.05,
    "alpha": 0.02, "S0": 9900, "E0": 50, "I0": 50, "Sq0": 0, "Eq0": 0,
    "H0": 0, "R0": 0, "days": 70, "dt": 1,
}
STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
INITIAL_NAMES = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


def isolation_free_config(config: dict) -> dict:
    """Return a copy of config with susceptible and exposed isolation switched off (baseline)."""
    baseline = dict(config)
    baseline["q"] = 0.0
    baseline["lambda_val"] = 0.0
    baseline["alpha"] = 0.0
    return baseline


class IsolationSEIRModel:
    """Seven-state SEIR with isolation.

    States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
    H (hospitalized), R (removed).
    Flows:
      S -> E   beta*S*I/N          S -> Sq  q*S           Sq -> S  alpha*Sq
      E -> I   sigma*E             E -> Eq  lambda_val*E  Eq -> R  gamma*Eq
      I -> H   deltaI*I            I -> R   gammaI*I      H -> R   deltaH*H
    Isolated individuals do not transmit. A rate of 0 disables that flow.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        for name in RATE_NAMES:
            setattr(self, name, require_nonnegative(name, cfg[name]))
        self.initial = {name: require_nonnegative(name, cfg[name]) for name in INITIAL_NAMES}
        check_initial_conditions(self.N, self.initial)
        self.days, self.dt = validate_time_parameters(cfg["days"], cfg["dt"])
        self.time = np.arange(self.days + 1, dtype=float)
        for name in STATE_NAMES:
            setattr(self, name, None)

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        S, E, I, Sq, Eq, H, _ = y
        infection = self.beta * S * I / self.N
        isolate_s = self.q * S
        release_sq = self.alpha * Sq
        isolate_e = self.lambda_val * E
        progress = self.sigma * E
        hospitalize = self.deltaI * I
        recover_i = self.gammaI * I
        discharge_h = self.deltaH * H
        recover_eq = self.gamma * Eq
        dS = -infection - isolate_s + release_sq
        dE = infection - progress - isolate_e
        dI = progress - hospitalize - recover_i
        dSq = isolate_s - release_sq
        dEq = isolate_e - recover_eq
        dH = hospitalize - discharge_h
        dR = recover_eq + recover_i + discharge_h
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self) -> None:
        """Integrate the model; sets attributes S, E, I, Sq, Eq, H, R (arrays, one per day)."""
        y0 = np.array([self.initial[name] for name in
                       ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")], dtype=float)
        traj = integrate_rk4(self._rhs, y0, self.days, self.dt)
        for index, name in enumerate(STATE_NAMES):
            setattr(self, name, traj[:, index])
        self.time = np.arange(self.days + 1, dtype=float)
