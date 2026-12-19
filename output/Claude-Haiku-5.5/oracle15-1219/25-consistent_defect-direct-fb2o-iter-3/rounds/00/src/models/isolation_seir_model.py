"""Improved SEIR model with isolation of susceptible and exposed individuals.

Seven compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised), R (removed).

Transitions:
    S  -> E   : beta*S*I/N         (infection)
    S  -> Sq  : q*S                (isolation of susceptibles)
    Sq -> S   : lambda_val*Sq      (release from isolation)
    E  -> I   : sigma*E            (progression to infectiousness)
    E  -> Eq  : q*E                (isolation of exposed)
    Eq -> R   : gamma*Eq           (isolated exposed cleared)
    Eq -> H   : alpha*Eq           (isolated exposed develop symptoms)
    I  -> H   : deltaI*I           (hospitalisation)
    I  -> R   : gammaI*I           (recovery without hospitalisation)
    H  -> R   : deltaH*H           (discharge)
A rate of 0 disables the corresponding transition.
"""

import math

import numpy as np

from models.common import (check_initial_conditions, check_number, check_positive,
                           check_time, is_finite_number, raise_if_errors, rk4_integrate)
from models.sir_model import BETA_MAX

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")
RATE_KEYS = ("sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")

DEFAULT_CONFIG = {
    "N": 58500000, "beta": 0.4, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
    "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05, "deltaH": 0.1, "alpha": 0.02,
    "S0": None, "E0": 300, "I0": 100, "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0,
    "days": 70, "dt": 1.0,
}


def collect_isolation_errors(cfg):
    """Return a list of parameter errors for the isolation SEIR model."""
    errors = []
    check_positive(errors, "N", cfg["N"])
    check_number(errors, "beta", cfg["beta"], minimum=0.0, maximum=BETA_MAX)
    for key in RATE_KEYS:
        check_number(errors, key, cfg[key], minimum=0.0)
    check_initial_conditions(errors, cfg["N"], {k: cfg[k] for k in INITIAL_KEYS})
    check_time(errors, cfg["days"], cfg["dt"])
    return errors


class IsolationSEIRModel:
    """SEIR model extended with isolation and hospital compartments."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        # Default S0 fills the population not assigned to other compartments.
        if cfg["S0"] is None and all(is_finite_number(cfg[k])
                                     for k in ("N",) + INITIAL_KEYS[1:]):
            cfg["S0"] = cfg["N"] - sum(cfg[k] for k in INITIAL_KEYS[1:])
        raise_if_errors(collect_isolation_errors(cfg))
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.rates = {k: float(cfg[k]) for k in RATE_KEYS}
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.initial = np.array([float(cfg[k]) for k in INITIAL_KEYS], dtype=float)
        denom = self.rates["deltaI"] + self.rates["gammaI"]
        if self.beta == 0:
            self.basic_reproduction_number = 0.0
        elif denom == 0:
            self.basic_reproduction_number = math.inf
        else:
            self.basic_reproduction_number = self.beta / denom
        # Output attributes populated by solve_ode()
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, y):
        """Right-hand side of the seven-state system."""
        S, E, I, Sq, Eq, H, R = y
        k = self.rates
        infection = self.beta * S * I / self.N
        iso_S = k["q"] * S
        release_Sq = k["lambda_val"] * Sq
        progression = k["sigma"] * E
        iso_E = k["q"] * E
        clear_Eq = k["gamma"] * Eq
        hosp_Eq = k["alpha"] * Eq
        hosp_I = k["deltaI"] * I
        rec_I = k["gammaI"] * I
        rec_H = k["deltaH"] * H
        dS = -infection - iso_S + release_Sq
        dE = infection - progression - iso_E
        dI = progression - hosp_I - rec_I
        dSq = iso_S - release_Sq
        dEq = iso_E - clear_Eq - hosp_Eq
        dH = hosp_I + hosp_Eq - rec_H
        dR = rec_I + rec_H + clear_Eq
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self):
        """Integrate the model; sets attributes S, E, I, Sq, Eq, H, R and time.

        Returns a dictionary with the same arrays for convenience.
        """
        traj = rk4_integrate(self._rhs, self.initial, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S, self.E, self.I = traj[:, 0], traj[:, 1], traj[:, 2]
        self.Sq, self.Eq, self.H, self.R = traj[:, 3], traj[:, 4], traj[:, 5], traj[:, 6]
        return {name: getattr(self, name) for name in ("time",) + STATE_NAMES}
