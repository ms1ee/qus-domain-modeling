"""Seven-state SEIR model with susceptible/exposed isolation and hospitalization.

States: S (susceptible), E (exposed), I (infectious), Sq (isolated susceptible),
Eq (isolated exposed), H (hospitalized), R (removed).

Transitions
-----------
Core transitions (seven types):
  1. S  -> E   beta * S * I / N        (infection)
  2. E  -> I   sigma * E               (progression)
  3. I  -> R   gamma * I               (recovery)
  4. I  -> H   deltaI * I              (hospitalization)
  5. H  -> R   gammaI * H              (hospital recovery)
  6. S  -> Sq  q * S                   (isolation of susceptibles)
  7. E  -> Eq  q * E                   (isolation of exposed)
Optional transitions (a rate of 0 disables them):
  8. Sq -> S   lambda_val * Sq         (release of isolated susceptibles)
  9. Eq -> H   deltaH * Eq             (isolated exposed hospitalized)
 10. Eq -> S   alpha * Eq              (release of isolated exposed)

Isolated individuals do not transmit the infection.
"""

import numpy as np

from models.base import (
    integrate_ode,
    require_non_negative,
    require_positive,
    validate_time_settings,
)

DEFAULT_CONFIG = {
    "N": 58500000,
    "beta": 0.5,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.0,
    "deltaH": 0.0,
    "alpha": 0.0,
    "S0": None,
    "E0": 0,
    "I0": 50,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation mechanisms (see module docstring)."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.q = require_non_negative("q", cfg["q"])
        self.deltaI = require_non_negative("deltaI", cfg["deltaI"])
        self.gammaI = require_non_negative("gammaI", cfg["gammaI"])
        self.lambda_val = require_non_negative("lambda_val", cfg["lambda_val"])
        self.deltaH = require_non_negative("deltaH", cfg["deltaH"])
        self.alpha = require_non_negative("alpha", cfg["alpha"])
        self.days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])

        E0 = require_non_negative("E0", cfg["E0"])
        I0 = require_non_negative("I0", cfg["I0"])
        Sq0 = require_non_negative("Sq0", cfg["Sq0"])
        Eq0 = require_non_negative("Eq0", cfg["Eq0"])
        H0 = require_non_negative("H0", cfg["H0"])
        R0 = require_non_negative("R0", cfg["R0"])
        others = E0 + I0 + Sq0 + Eq0 + H0 + R0
        if cfg["S0"] is None:
            S0 = self.N - others
        else:
            S0 = require_non_negative("S0", cfg["S0"])
        if S0 < 0 or S0 + others > self.N * (1.0 + 1e-12):
            raise ValueError("initial compartments exceed the total population N")
        self.initial_state = np.array([S0, E0, I0, Sq0, Eq0, H0, R0], dtype=float)

        # Outputs filled by solve_ode()
        self.time = None
        self.trajectory = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _rhs(self, y):
        """Right-hand side of the seven-state system (total population conserved)."""
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N
        progression = self.sigma * E
        recovery = self.gamma * I
        hospitalization = self.deltaI * I
        hospital_recovery = self.gammaI * H
        isolate_s = self.q * S
        isolate_e = self.q * E
        release_sq = self.lambda_val * Sq
        hospitalize_eq = self.deltaH * Eq
        release_eq = self.alpha * Eq

        dS = -infection - isolate_s + release_sq + release_eq
        dE = infection - progression - isolate_e
        dI = progression - recovery - hospitalization
        dSq = isolate_s - release_sq
        dEq = isolate_e - hospitalize_eq - release_eq
        dH = hospitalization + hospitalize_eq - hospital_recovery
        dR = recovery + hospital_recovery
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self):
        """Integrate the model and set the state attributes (one value per day)."""
        traj = integrate_ode(self._rhs, self.initial_state, self.days, self.dt)
        self.trajectory = traj
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
