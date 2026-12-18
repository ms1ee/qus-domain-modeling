"""Seven-state SEIR model with isolation mechanisms and hospital treatment (PRD 2.3).

States: S (susceptible), E (exposed), I (infectious), Sq (isolated susceptible),
Eq (isolated exposed), H (hospitalised), R (recovered).

Transitions (per-day rates):
    S  -> E   beta * S * I / N     infection
    S  -> Sq  q * S                susceptible isolation
    Sq -> S   alpha * Sq           release from isolation
    E  -> I   sigma * E            progression to infectiousness
    E  -> Eq  lambda_val * E       exposed isolation
    Eq -> E   alpha * Eq           release of isolated exposed
    Eq -> I   deltaH * Eq          progression of isolated exposed
    I  -> H   deltaI * I           hospitalisation
    I  -> R   gamma * I            recovery without hospitalisation
    H  -> R   gammaI * H           recovery in hospital

Total population N is conserved. A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models.integrator import integrate
from validation import require_days, require_range, require_time_step

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.1,
    "deltaH": 0.1,
    "alpha": 0.1,
    "S0": 9900,
    "E0": 50,
    "I0": 50,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")


class IsolationSEIRModel:
    """Seven-state SEIR model with susceptible/exposed isolation and hospitalisation."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = require_range("N", cfg["N"], low=1)
        for key in RATE_KEYS:
            setattr(self, key, require_range(key, cfg[key], low=0))
        self.initial = {}
        for name, key in (("S", "S0"), ("E", "E0"), ("I", "I0"), ("Sq", "Sq0"),
                          ("Eq", "Eq0"), ("H", "H0"), ("R", "R0")):
            self.initial[name] = require_range(key, cfg[key], low=0)
        total = sum(self.initial.values())
        if total > self.N * (1 + 1e-9):
            raise ValueError(f"initial compartments sum to {total}, exceeding N = {self.N}")
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, t, y):
        """Right-hand side of the seven-state system."""
        s_val, e_val, i_val, sq, eq, h_val, _ = y
        infection = self.beta * s_val * i_val / self.N
        d_s = -infection - self.q * s_val + self.alpha * sq
        d_sq = self.q * s_val - self.alpha * sq
        d_e = infection - (self.sigma + self.lambda_val) * e_val + self.alpha * eq
        d_eq = self.lambda_val * e_val - (self.alpha + self.deltaH) * eq
        d_i = self.sigma * e_val + self.deltaH * eq - (self.deltaI + self.gamma) * i_val
        d_h = self.deltaI * i_val - self.gammaI * h_val
        d_r = self.gamma * i_val + self.gammaI * h_val
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Integrate the system and set attributes S, E, I, Sq, Eq, H, R and time.

        Each attribute is a numpy array with one value per day, day 0..days.
        """
        y0 = [self.initial[name] for name in STATE_NAMES]
        traj = integrate(self._rhs, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
