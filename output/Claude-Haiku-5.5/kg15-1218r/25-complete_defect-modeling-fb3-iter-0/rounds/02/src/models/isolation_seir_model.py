"""Seven-state SEIR model with isolation (quarantine) and hospital treatment.

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised) and R (removed).

Transitions (rates per day; a rate of 0 disables that transition):
    S  -> E   : beta * S * I / N        (infection)
    S  -> Sq  : q * S                   (susceptible isolation)
    Sq -> S   : alpha * Sq              (release from isolation)
    E  -> I   : sigma * E               (onset of infectiousness)
    E  -> Eq  : lambda_val * E          (exposed isolation)
    Eq -> R   : gamma * Eq              (recovery of isolated exposed)
    I  -> H   : deltaI * I              (hospitalisation)
    I  -> R   : gammaI * I              (recovery without hospitalisation)
    H  -> R   : deltaH * H              (recovery in hospital)
"""

import time

import numpy as np

from .numerics import (check_closed_population, check_nonnegative,
                       check_positive, check_time_settings, rk4_integrate)

RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")
INITIAL_NAMES = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.05,
    "alpha": 0.01,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation and hospitalisation."""

    def __init__(self, config=None):
        user_config = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user_config}
        if "S0" not in user_config:
            cfg["S0"] = cfg["N"] - sum(cfg[name] for name in INITIAL_NAMES[1:])
        self.N = check_positive("N", cfg["N"])
        for name in RATE_NAMES:
            setattr(self, name, check_nonnegative(name, cfg[name]))
        for name in INITIAL_NAMES:
            setattr(self, name, check_nonnegative(name, cfg[name]))
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        check_closed_population(
            self.N, [getattr(self, name) for name in INITIAL_NAMES])
        self.time = np.arange(self.days + 1)
        self.last_run_seconds = 0.0

    def _rhs(self, y):
        """Right-hand side of the seven-state system.

        State order: S, E, I, Sq, Eq, H, R.
        """
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        quarantine = self.q * s
        release = self.alpha * sq
        latent_isolation = self.lambda_val * e
        return np.array([
            -infection - quarantine + release,
            infection - self.sigma * e - latent_isolation,
            self.sigma * e - (self.deltaI + self.gammaI) * i,
            quarantine - release,
            latent_isolation - self.gamma * eq,
            self.deltaI * i - self.deltaH * h,
            self.gammaI * i + self.deltaH * h + self.gamma * eq,
        ])

    def solve_ode(self):
        """Integrate the system and set the state arrays as attributes.

        Sets ``S, E, I, Sq, Eq, H, R`` (numpy arrays, one value per day)
        and ``time``.
        """
        start = time.perf_counter()
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        traj = np.clip(rk4_integrate(self._rhs, y0, self.days, self.dt), 0.0, None)
        self.time = np.arange(self.days + 1)
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.Sq = traj[:, 3]
        self.Eq = traj[:, 4]
        self.H = traj[:, 5]
        self.R = traj[:, 6]
        self.last_run_seconds = time.perf_counter() - start
