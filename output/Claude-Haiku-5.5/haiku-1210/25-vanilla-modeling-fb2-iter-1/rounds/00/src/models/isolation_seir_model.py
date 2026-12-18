"""Seven-state SEIR model with susceptible isolation, exposed isolation and hospitalization.

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed), H (hospitalized), R.

Transitions:
    S  -> E   rate beta*S*I/N          (infection)
    S  -> Sq  rate q                   (susceptible isolation)
    Sq -> S   rate lambda_val          (release from isolation)
    E  -> I   rate sigma               (incubation end)
    E  -> Eq  rate q                   (exposed isolation)
    Eq -> E   rate lambda_val          (release from isolation)
    Eq -> I   rate deltaH              (isolated exposed become infectious)
    I  -> H   rate deltaI              (hospitalization)
    I  -> R   rate gamma               (natural recovery)
    H  -> R   rate gammaI              (hospital recovery)
    R  -> S   rate alpha               (loss of immunity; 0 disables)
A rate of 0 disables the corresponding transition.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.integrator import rk4_integrate
from models.validation import raise_if_invalid, validate_config
from project_config import DEFAULT_ISOLATION_CONFIG


class IsolationSEIRModel:
    """Seven-state isolation SEIR model solved as an ODE system."""

    STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        if config is not None and not isinstance(config, dict):
            raise ValueError("config must be a dictionary or None")
        cfg = {**DEFAULT_ISOLATION_CONFIG, **(config or {})}
        raise_if_invalid(
            validate_config(
                cfg,
                nonnegative=("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
                             "lambda_val", "deltaH", "alpha"),
                compartments=("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0"),
            )
        )
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.q = float(cfg["q"])
        self.deltaI = float(cfg["deltaI"])
        self.gammaI = float(cfg["gammaI"])
        self.lambda_val = float(cfg["lambda_val"])
        self.deltaH = float(cfg["deltaH"])
        self.alpha = float(cfg["alpha"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.initial_state = np.array(
            [cfg["S0"], cfg["E0"], cfg["I0"], cfg["Sq0"], cfg["Eq0"], cfg["H0"], cfg["R0"]],
            dtype=float,
        )
        self.S: Optional[np.ndarray] = None
        self.E: Optional[np.ndarray] = None
        self.I: Optional[np.ndarray] = None
        self.Sq: Optional[np.ndarray] = None
        self.Eq: Optional[np.ndarray] = None
        self.H: Optional[np.ndarray] = None
        self.R: Optional[np.ndarray] = None
        self.time: Optional[np.ndarray] = None

    def _rhs(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state ODE system."""
        s, e, i, sq, eq, h, r = y
        population = float(self.N)
        infection = self.beta * s * i / population
        q = self.q
        lam = self.lambda_val
        d_h = self.deltaH

        ds = -infection - q * s + lam * sq + self.alpha * r
        de = infection - self.sigma * e - q * e + lam * eq
        dsq = q * s - lam * sq
        deq = q * e - lam * eq - d_h * eq
        di = self.sigma * e + d_h * eq - self.deltaI * i - self.gamma * i
        dh = self.deltaI * i - self.gammaI * h
        dr = self.gamma * i + self.gammaI * h - self.alpha * r
        return np.array([ds, de, di, dsq, deq, dh, dr])

    def solve_ode(self) -> Dict[str, np.ndarray]:
        """Solve the model and store one value per day in the attributes S..R.

        Returns the same arrays as a dictionary (including "time").
        """
        traj = rk4_integrate(self._rhs, self.initial_state, self.days, self.dt)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
        self.time = np.arange(self.days + 1, dtype=float)
        return {
            "time": self.time,
            "S": self.S,
            "E": self.E,
            "I": self.I,
            "Sq": self.Sq,
            "Eq": self.Eq,
            "H": self.H,
            "R": self.R,
        }
