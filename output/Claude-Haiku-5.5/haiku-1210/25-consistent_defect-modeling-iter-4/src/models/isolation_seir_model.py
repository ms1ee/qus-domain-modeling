"""Improved SEIR model with susceptible isolation (Sq), exposed isolation (Eq)
and hospital treatment (H).

States: S, E, I, Sq, Eq, H, R.

Transitions (rates per day):
  1. S  -> E   beta*S*I/N         (infection)
  2. E  -> I   sigma*E            (end of incubation)
  3. S  -> Sq  q*S*I              (contact-tracing isolation of susceptibles)
  4. E  -> Eq  q*E*I              (contact-tracing isolation of exposed)
  5. I  -> H   deltaI*I           (hospitalisation)
  6. I  -> R   gammaI*I           (recovery without hospitalisation)
  7. H  -> R   deltaH*H           (discharge from hospital)
  8. Sq -> S   lambda_val*Sq      (release from susceptible isolation, optional)
  9. Eq -> E   alpha*Eq           (release from exposed isolation, optional)

The seven core transitions are listed first; the two release transitions
(8, 9) return isolated individuals to the chain and are disabled when their
rate is 0. ``transition_count`` reports the total number of transition types.
"""

from __future__ import annotations

import logging

import numpy as np

from models.base import conservation_error, derive_susceptible, integrate_rk4, safe_ratio
from models.validation import ParameterValidator, raise_if_invalid

logger = logging.getLogger(__name__)


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation compartments."""

    DEFAULTS = {
        "N": 10000,
        "beta": 0.35,
        "sigma": 0.2,
        "gamma": 0.1,
        "q": 1e-6,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.05,
        "alpha": 0.05,
        "S0": None,
        "E0": 0,
        "I0": 1,
        "Sq0": 0,
        "Eq0": 0,
        "H0": 0,
        "R0": 0,
        "days": 70,
        "dt": 1.0,
    }

    STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")
    transition_count = 9

    def __init__(self, config):
        cfg = dict(self.DEFAULTS)
        cfg.update(config or {})
        if cfg.get("S0") is None:
            cfg["S0"] = derive_susceptible(cfg, ["E0", "I0", "Sq0", "Eq0", "H0", "R0"])
        raise_if_invalid(ParameterValidator().validate("isolation_seir", cfg))
        self.config = cfg
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.q = float(cfg["q"])
        self.deltaI = float(cfg["deltaI"])
        self.gammaI = float(cfg["gammaI"])
        self.lambda_val = float(cfg["lambda_val"])
        self.deltaH = float(cfg["deltaH"])
        self.alpha = float(cfg["alpha"])
        self.initial_state = np.array([
            int(cfg["S0"]), int(cfg["E0"]), int(cfg["I0"]), int(cfg["Sq0"]),
            int(cfg["Eq0"]), int(cfg["H0"]), int(cfg["R0"]),
        ], dtype=float)
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.basic_reproduction_number = safe_ratio(self.beta, self.gamma)
        self.conservation_error = 0.0
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self.time = None

    def _derivatives(self, y):
        s, e, i, sq, eq, h, r = y
        n = self.N
        infection = self.beta * s * i / n            # S -> E
        iso_s = self.q * s * i                       # S -> Sq
        iso_e = self.q * e * i                       # E -> Eq
        release_s = self.lambda_val * sq             # Sq -> S
        release_e = self.alpha * eq                  # Eq -> E
        to_i = self.sigma * e                        # E -> I
        to_h = self.deltaI * i                       # I -> H
        rec_i = self.gammaI * i                      # I -> R
        rec_h = self.deltaH * h                      # H -> R
        d_s = -infection - iso_s + release_s
        d_e = infection - to_i - iso_e + release_e
        d_i = to_i - to_h - rec_i
        d_sq = iso_s - release_s
        d_eq = iso_e - release_e
        d_h = to_h - rec_h
        d_r = rec_i + rec_h
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self):
        """Integrate the model and set attributes S, E, I, Sq, Eq, H, R, time."""
        traj = integrate_rk4(self._derivatives, self.initial_state, self.days, self.dt)
        self.conservation_error = conservation_error(traj, self.N)
        if self.conservation_error > 1e-6 * self.N:
            logger.warning("Isolation SEIR conservation error %.3g", self.conservation_error)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
        self.time = np.arange(traj.shape[0], dtype=float)

    def solution(self) -> dict:
        """Return the last solution as a dictionary of arrays."""
        if self.S is None:
            self.solve_ode()
        return {"time": self.time, "S": self.S, "E": self.E, "I": self.I,
                "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R}
