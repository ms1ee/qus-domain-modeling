"""Seven-compartment SEIR model with isolation (quarantine) and hospitalisation.

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised), R (removed).

Transitions (rate per person per day):
    S  -> E   beta*S*I/N          (infection, only from I)
    S  -> Sq  q*S                 (susceptible isolation)
    Sq -> S   lambda_val*Sq       (release from isolation)
    E  -> I   sigma*E             (symptom onset / incubation end)
    E  -> Eq  alpha*E             (exposed isolation)
    Eq -> I   deltaH*Eq           (isolated exposed become infectious)
    I  -> H   deltaI*I            (hospitalisation)
    I  -> R   gamma*I             (recovery without hospital)
    H  -> R   gammaI*H            (recovery in hospital)

A rate of 0 disables the corresponding transition.
"""

import numpy as np

from app_config import DEFAULT_PARAMETERS
from models._common import (integrate_daily, require_days, require_number,
                            require_population, require_time_step)

RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")
# Ordered to match the state vector (S, E, I, Sq, Eq, H, R).
INITIAL_NAMES = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation measures."""

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = dict(DEFAULT_PARAMETERS["ISOLATION_SEIR"])
        cfg.update(user)
        self.config = cfg
        self.N = require_number("N", cfg["N"], minimum=0, allow_equal=False)
        for name in RATE_NAMES:
            if name == "sigma":
                value = require_number("sigma", cfg["sigma"], minimum=0,
                                       allow_equal=False)
            else:
                value = require_number(name, cfg[name], minimum=0)
            setattr(self, name, value)
        # If only N is overridden, the susceptible count follows N.
        if "S0" not in user:
            others = sum(float(cfg[k]) for k in INITIAL_NAMES if k != "S0")
            cfg["S0"] = self.N - others
        self.initial = {name: require_number(name, cfg[name], minimum=0)
                        for name in INITIAL_NAMES}
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        require_population(self.N, self.initial)
        self.time = np.arange(self.days + 1, dtype=float)
        # Result arrays, filled by solve_ode().
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, y):
        """Right-hand side of the seven-state ODE system."""
        s, e, i, sq, eq, h, r = y
        s2e = self.beta * s * i / self.N
        s2sq = self.q * s
        sq2s = self.lambda_val * sq
        e2i = self.sigma * e
        e2eq = self.alpha * e
        eq2i = self.deltaH * eq
        i2h = self.deltaI * i
        i2r = self.gamma * i
        h2r = self.gammaI * h
        return np.array([
            -s2e - s2sq + sq2s,            # S
            s2e - e2i - e2eq,              # E
            e2i + eq2i - i2h - i2r,        # I
            s2sq - sq2s,                   # Sq
            e2eq - eq2i,                   # Eq
            i2h - h2r,                     # H
            i2r + h2r,                     # R
        ])

    def solve_ode(self):
        """Integrate the system; sets attributes S, E, I, Sq, Eq, H, R (daily arrays)."""
        y0 = [self.initial[name] for name in INITIAL_NAMES]
        traj = integrate_daily(self._rhs, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
