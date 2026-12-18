"""Seven-compartment SEIR model with isolation and hospital treatment.

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised) and R (removed).

Transitions (rates per day):
  S  -> E   : beta * S * I / N              (infection)
  S  -> Sq  : q * S * I                     (isolation triggered by infectious contact)
  Sq -> S   : lambda_val * Sq               (release from isolation)
  E  -> I   : sigma * E                     (onset of infectiousness)
  E  -> Eq  : alpha * E                     (exposed isolation)
  Eq -> H   : deltaH * Eq                   (isolated exposed moved to hospital)
  I  -> H   : deltaI * I                    (hospitalisation)
  I  -> R   : gamma * I                    (recovery without hospital)
  H  -> R   : gammaI * H                   (recovery in hospital)

A rate of 0 disables the corresponding transition.
"""

from typing import Dict

import numpy as np

from .common import (require_days, require_nonnegative, require_population_sum,
                     require_positive, require_time_step, rk4_daily)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.5,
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
    "dt": 1.0,
}

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """SEIR model extended with isolation (Sq, Eq) and hospital (H) compartments."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.q = require_nonnegative("q", cfg["q"])
        self.deltaI = require_nonnegative("deltaI", cfg["deltaI"])
        self.gammaI = require_nonnegative("gammaI", cfg["gammaI"])
        self.lambda_val = require_nonnegative("lambda_val", cfg["lambda_val"])
        self.deltaH = require_nonnegative("deltaH", cfg["deltaH"])
        self.alpha = require_nonnegative("alpha", cfg["alpha"])
        self.initial_state = {
            "S": require_nonnegative("S0", cfg["S0"]),
            "E": require_nonnegative("E0", cfg["E0"]),
            "I": require_nonnegative("I0", cfg["I0"]),
            "Sq": require_nonnegative("Sq0", cfg["Sq0"]),
            "Eq": require_nonnegative("Eq0", cfg["Eq0"]),
            "H": require_nonnegative("H0", cfg["H0"]),
            "R": require_nonnegative("R0", cfg["R0"]),
        }
        require_population_sum(self.N, self.initial_state)
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-compartment system."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        isolate_s = self.q * s * i
        release_s = self.lambda_val * sq
        progression = self.sigma * e
        isolate_e = self.alpha * e
        exposed_to_hosp = self.deltaH * eq
        hospitalise = self.deltaI * i
        recover_i = self.gamma * i
        recover_h = self.gammaI * h
        return np.array([
            -infection - isolate_s + release_s,              # S
            infection - progression - isolate_e,             # E
            progression - hospitalise - recover_i,           # I
            isolate_s - release_s,                           # Sq
            isolate_e - exposed_to_hosp,                     # Eq
            hospitalise + exposed_to_hosp - recover_h,       # H
            recover_i + recover_h,                           # R
        ])

    def solve_ode(self) -> Dict[str, np.ndarray]:
        """Integrate the system and set attributes S, E, I, Sq, Eq, H, R (one value per day)."""
        y0 = [self.initial_state[name] for name in STATE_NAMES]
        traj = rk4_daily(self._derivatives, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
        return self.results()

    def results(self) -> Dict[str, np.ndarray]:
        """Return the last computed trajectories as a dictionary."""
        if self.S is None:
            raise RuntimeError("solve_ode() must be called before results()")
        out = {name: getattr(self, name) for name in STATE_NAMES}
        out["time"] = self.time
        return out

    def population_error(self) -> float:
        """Maximum deviation of the total population from N (consistency check)."""
        if self.S is None:
            raise RuntimeError("solve_ode() must be called first")
        total = sum(getattr(self, name) for name in STATE_NAMES)
        return float(np.max(np.abs(total - self.N)))
