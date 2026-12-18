"""Improved SEIR model with isolation mechanisms and hospital treatment (PRD 2.3).

Seven compartments: S, E, I, Sq (susceptible in isolation), Eq (exposed in
isolation), H (hospital treatment) and R. Transitions:

    S  -> E   beta*S*I/N     infection
    S  -> Sq  q*S            isolation of susceptibles
    Sq -> S   alpha*Sq       release from isolation (optional, alpha = 0 disables)
    E  -> I   sigma*E        onset of infectiousness
    E  -> Eq  lambda*E       isolation of exposed people (optional, lambda = 0 disables)
    Eq -> R   gamma*Eq       recovery of isolated exposed people
    I  -> H   deltaI*I       hospitalization
    I  -> R   gammaI*I       recovery of infectious people
    H  -> R   deltaH*H       discharge from hospital (optional, deltaH = 0 disables)
"""

import numpy as np

from models.base import (check_time_grid, integrate_rk4, merge_config,
                         require_non_negative, require_population_balance,
                         require_positive_int)

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("E0", "I0", "Sq0", "Eq0", "H0", "R0")

# PRD: isolation rate q=0.000001, hospitalization deltaI=0.13, recovery gammaI=0.007,
# 70 days. The remaining values are documented assumptions.
DEFAULT_CONFIG = {
    "N": 58500000,
    "beta": 0.3,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.05,
    "alpha": 0.01,
    "S0": None,       # None -> N minus all other initial compartments
    "E0": 100,
    "I0": 50,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation of susceptible and exposed people."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.model_name = "IsolationSEIR"
        self.N = require_positive_int("N", cfg["N"])
        # Rates are per day; a rate of 0 disables the corresponding transition.
        for key in RATE_KEYS:
            setattr(self, key, require_non_negative(key, cfg[key]))
        initial = {key: require_non_negative(key, cfg[key]) for key in INITIAL_KEYS}
        if cfg["S0"] is None:
            s0 = self.N - sum(initial.values())
        else:
            s0 = cfg["S0"]
        self.S0 = require_non_negative("S0", s0)
        balance = {"S0": self.S0, "E0": initial["E0"], "I0": initial["I0"],
                   "Sq0": initial["Sq0"], "Eq0": initial["Eq0"],
                   "H0": initial["H0"], "R0": initial["R0"]}
        require_population_balance(self.N, balance)
        self.initial_state = np.array(
            [self.S0, initial["E0"], initial["I0"], initial["Sq0"],
             initial["Eq0"], initial["H0"], initial["R0"]], dtype=float)
        self.days, self.steps_per_day = check_time_grid(cfg["days"], cfg["dt"])
        self.dt = float(cfg["dt"])
        self.time = np.arange(self.days + 1, dtype=float)
        # State arrays are filled by solve_ode().
        for name in STATE_NAMES:
            setattr(self, name, None)

    def _derivatives(self, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, _r = y
        infection = self.beta * s * i / self.N     # S -> E
        isolate_s = self.q * s                     # S -> Sq
        release_s = self.alpha * sq                # Sq -> S
        progression = self.sigma * e               # E -> I
        isolate_e = self.lambda_val * e            # E -> Eq
        hospitalization = self.deltaI * i          # I -> H
        recovery_i = self.gammaI * i               # I -> R
        discharge = self.deltaH * h                # H -> R
        recovery_eq = self.gamma * eq              # Eq -> R
        return np.array([
            -infection - isolate_s + release_s,
            infection - progression - isolate_e,
            progression - hospitalization - recovery_i,
            isolate_s - release_s,
            isolate_e - recovery_eq,
            hospitalization - discharge,
            recovery_i + discharge + recovery_eq,
        ])

    def solve_ode(self):
        """Integrate the system and set the arrays S, E, I, Sq, Eq, H, R (one value per day)."""
        trajectory = integrate_rk4(self._derivatives, self.initial_state,
                                   self.days, self.dt)
        for index, name in enumerate(STATE_NAMES):
            setattr(self, name, trajectory[:, index].copy())
        self.time = np.arange(self.days + 1, dtype=float)
