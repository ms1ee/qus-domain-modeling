"""Seven-compartment SEIR model with isolation and hospitalisation.

Compartments: S (susceptible), E (exposed), I (infectious), Sq (susceptible in
isolation), Eq (exposed in isolation), H (hospitalised), R (removed).

Transitions (rates per day unless noted):
  S  -> E   beta * S * I / N            (community transmission)
  S  -> Sq  q * S * I                   (isolation of susceptibles, scaled by detected cases)
  Sq -> S   lambda_val * Sq             (release from isolation)
  E  -> I   sigma * E                   (onset of infectiousness)
  E  -> Eq  q * E * I                   (isolation of exposed individuals)
  Eq -> H   alpha * Eq                  (isolated exposed progressing to hospital)
  Eq -> R   gamma * Eq                  (isolated exposed recovering without hospital)
  I  -> H   deltaI * I                  (hospitalisation of infectious individuals)
  I  -> R   gammaI * I                  (recovery of infectious individuals)
  H  -> R   deltaH * H                  (discharge from hospital)

A rate of 0 disables the corresponding transition.
"""

import numpy as np

from models.integrators import rk4_integrate
from validation import fill_susceptible, raise_if_invalid, validate_params

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """SEIR model with isolation measures and hospital treatment."""

    DEFAULT_CONFIG = {
        "N": 1000000, "beta": 0.3, "sigma": 0.2, "gamma": 0.1, "q": 1e-6,
        "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.02, "deltaH": 0.05,
        "alpha": 0.02, "S0": 999990, "E0": 0, "I0": 10, "Sq0": 0, "Eq0": 0,
        "H0": 0, "R0": 0, "days": 70, "dt": 1.0,
    }

    NONNEG_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
                   "lambda_val", "deltaH", "alpha")
    INIT_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")

    def __init__(self, config=None):
        user_cfg = dict(config or {})
        cfg = dict(self.DEFAULT_CONFIG)
        cfg.update(user_cfg)
        fill_susceptible(cfg, user_cfg, other_keys=("E0", "I0", "Sq0", "Eq0", "H0", "R0"))
        errors = validate_params("Isolation SEIR", cfg, nonneg_keys=self.NONNEG_KEYS,
                                 init_keys=self.INIT_KEYS)
        raise_if_invalid("Isolation SEIR", errors)

        self.config = cfg
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.q = float(cfg["q"])
        self.deltaI = float(cfg["deltaI"])
        self.gammaI = float(cfg["gammaI"])
        self.lambda_val = float(cfg["lambda_val"])
        self.deltaH = float(cfg["deltaH"])
        self.alpha = float(cfg["alpha"])
        self.days = int(round(cfg["days"]))
        self.dt = float(cfg["dt"])
        self.initial_state = [float(cfg[k]) for k in
                              ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")]
        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, y):
        """Right-hand side of the seven-compartment system."""
        s_val, e_val, i_val, sq, eq, h_val, r_val = y
        infection = self.beta * s_val * i_val / self.N
        iso_s = self.q * s_val * i_val
        release_sq = self.lambda_val * sq
        progression = self.sigma * e_val
        iso_e = self.q * e_val * i_val
        eq_to_h = self.alpha * eq
        eq_to_r = self.gamma * eq
        i_to_h = self.deltaI * i_val
        i_to_r = self.gammaI * i_val
        h_to_r = self.deltaH * h_val

        d_s = -infection - iso_s + release_sq
        d_e = infection - progression - iso_e
        d_i = progression - i_to_h - i_to_r
        d_sq = iso_s - release_sq
        d_eq = iso_e - eq_to_h - eq_to_r
        d_h = i_to_h + eq_to_h - h_to_r
        d_r = i_to_r + eq_to_r + h_to_r
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Integrate the system and set attributes S, E, I, Sq, Eq, H, R, time.

        Returns a dict with the same arrays for convenience.
        """
        traj = rk4_integrate(self._rhs, self.initial_state, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
        return {name: getattr(self, name) for name in STATE_NAMES} | {"time": self.time}
