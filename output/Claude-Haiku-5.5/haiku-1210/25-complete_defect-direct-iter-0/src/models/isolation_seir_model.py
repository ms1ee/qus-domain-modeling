"""Improved SEIR model with isolation mechanisms (seven states).

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospital treatment), R (recovered).

Transitions (rate notation in parentheses):
    S  -> E    infection                      beta * S * I / N
    S  -> Sq   contact-triggered isolation    q * I * S
    Sq -> S    release from isolation         lambda_val * Sq
    E  -> I    incubation completion          sigma * E
    E  -> Eq   contact-triggered isolation    q * I * E
    Eq -> E    release from isolation         alpha * Eq
    Eq -> H    isolated case develops disease deltaH * Eq
    I  -> H    hospitalisation                deltaI * I
    I  -> R    natural recovery               gamma * I
    H  -> R    hospital discharge/recovery    gammaI * H

Setting a rate to zero disables the corresponding transition
(q = 0 switches isolation off entirely).
"""

import numpy as np

from models.base import (check_days, check_dt, check_number,
                         check_population, integrate_daily, merge_config)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.05,
    "S0": 9990,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

_RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")
_INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """Seven-state SEIR model with susceptible and exposed isolation."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        for key in _RATE_KEYS:
            setattr(self, key, check_number(key, cfg[key], minimum=0))
        self.initial_state = [
            check_number(key, cfg[key], minimum=0) for key in _INITIAL_KEYS
        ]
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        check_population(self.N, dict(zip(_INITIAL_KEYS, self.initial_state)),
                         exact=True)
        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, y):
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, _ = y
        n = self.N
        infection = self.beta * s * i / n
        iso_s = self.q * i * s
        rel_s = self.lambda_val * sq
        iso_e = self.q * i * e
        rel_e = self.alpha * eq
        incubation = self.sigma * e
        hosp_from_eq = self.deltaH * eq
        hosp_from_i = self.deltaI * i
        recover_i = self.gamma * i
        recover_h = self.gammaI * h

        ds = -infection - iso_s + rel_s
        de = infection - iso_e + rel_e - incubation
        di = incubation - hosp_from_i - recover_i
        dsq = iso_s - rel_s
        deq = iso_e - rel_e - hosp_from_eq
        dh = hosp_from_i + hosp_from_eq - recover_h
        dr = recover_i + recover_h
        return np.array([ds, de, di, dsq, deq, dh, dr])

    def solve_ode(self):
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R."""
        traj = integrate_daily(self._rhs, self.initial_state, self.days, self.dt)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
        self.time = np.arange(self.days + 1, dtype=float)

    def get_results(self):
        """Return the last solution as a dictionary of arrays (call solve_ode first)."""
        if self.time is None:
            raise RuntimeError("solve_ode() must be called before get_results()")
        return {
            "time": self.time, "N": self.N,
            "S": self.S, "E": self.E, "I": self.I,
            "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R,
        }
