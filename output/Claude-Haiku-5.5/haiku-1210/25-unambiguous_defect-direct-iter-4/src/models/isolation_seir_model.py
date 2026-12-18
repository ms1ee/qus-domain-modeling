"""Improved SEIR model with isolation of susceptible and exposed people and hospital treatment.

Seven compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised) and R. Transitions (rates per day):

1. S  -> E   : beta * S * I / N           (infection)
2. S  -> Sq  : q * S * I                   (isolation of susceptibles after contact)
3. Sq -> S   : lambda_val * Sq             (release from isolation)
4. E  -> I   : sigma * E                   (symptom onset)
5. E  -> Eq  : alpha * E                   (isolation of exposed individuals)
6. Eq -> I   : sigma * Eq                  (isolated exposed become infectious)
7. Eq -> R   : gamma * Eq                  (clearance of isolated exposed)
8. I  -> H   : deltaI * I                  (hospitalisation)
9. I  -> R   : gammaI * I                  (recovery at home)
10. H -> R   : deltaH * H                  (discharge from hospital)

A rate of 0 disables the corresponding transition.
"""

import numpy as np

from config import get_parameters
from models.ode_utils import rk4_integrate
from validation import (
    require_nonnegative,
    require_positive,
    require_positive_int,
    require_population_split,
)

RATE_KEYS = (
    "beta", "sigma", "gamma", "q", "deltaI", "gammaI",
    "lambda_val", "deltaH", "alpha",
)
COMPARTMENT_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation measures."""

    def __init__(self, config=None):
        cfg = get_parameters("isolation_seir", config)
        self.N = require_positive("N", cfg["N"])
        for key in RATE_KEYS:
            setattr(self, key, require_nonnegative(key, cfg[key]))
        values = {key: require_nonnegative(key, cfg[key]) for key in COMPARTMENT_KEYS}
        for key, value in values.items():
            setattr(self, key, value)
        require_population_split(self.N, values)
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.config = cfg
        # Results, populated by solve_ode()
        self.time = None
        self.solution = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        isolate_s = self.q * s * i
        release_s = self.lambda_val * sq
        progression = self.sigma * e
        isolate_e = self.alpha * e
        progression_eq = self.sigma * eq
        recover_eq = self.gamma * eq
        hospitalise = self.deltaI * i
        recover_i = self.gammaI * i
        discharge = self.deltaH * h

        d_s = -infection - isolate_s + release_s
        d_e = infection - progression - isolate_e
        d_i = progression - hospitalise - recover_i + progression_eq
        d_sq = isolate_s - release_s
        d_eq = isolate_e - progression_eq - recover_eq
        d_h = hospitalise - discharge
        d_r = recover_i + recover_eq + discharge
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Integrate the model and set the attributes S, E, I, Sq, Eq, H, R, time."""
        initial = [
            self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0,
        ]
        traj = rk4_integrate(self._rhs, initial, self.days, self.dt)
        self.solution = traj
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.Sq = traj[:, 3]
        self.Eq = traj[:, 4]
        self.H = traj[:, 5]
        self.R = traj[:, 6]
