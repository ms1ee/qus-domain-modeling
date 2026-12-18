"""SEIR model with isolation mechanisms (seven-compartment isolation model).

Compartments: S, E, I, Sq (isolated susceptibles), Eq (isolated exposed),
H (hospitalised infectious), R (removed).

Transitions (rates per day):
    S  -> E   beta * S * I / N           (transmission)
    S  -> Sq  q * S                      (susceptible isolation)
    Sq -> S   lambda_val * Sq            (release from isolation)
    E  -> I   sigma * E                  (onset of infectiousness)
    E  -> Eq  alpha * E                  (exposed isolation)
    Eq -> I   deltaH * Eq                (isolated exposed become infectious)
    I  -> H   deltaI * I                 (hospitalisation)
    I  -> R   gamma * I                  (recovery)
    H  -> R   gammaI * H                 (recovery in hospital)
A rate of 0 disables the corresponding transition.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from .base import merge_config, require_compartment_sum, require_positive, require_time_step
from .integrators import rk4_daily
from .seir_model import SEIRModel

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 11000000,
    "beta": 0.5,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.05,
    "S0": None,  # None -> N - E0 - I0 - Sq0 - Eq0 - H0 - R0
    "E0": 50,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel(SEIRModel):
    """SEIR extension with susceptible, exposed and hospital isolation compartments."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        n = require_positive("total population N", cfg["N"])
        e0 = require_positive("E0", cfg["E0"], allow_zero=True)
        i0 = require_positive("I0", cfg["I0"], allow_zero=True)
        sq0 = require_positive("Sq0", cfg["Sq0"], allow_zero=True)
        eq0 = require_positive("Eq0", cfg["Eq0"], allow_zero=True)
        h0 = require_positive("H0", cfg["H0"], allow_zero=True)
        r0 = require_positive("R0", cfg["R0"], allow_zero=True)
        if cfg["S0"] is None:
            s0 = n - e0 - i0 - sq0 - eq0 - h0 - r0
        else:
            s0 = require_positive("S0", cfg["S0"], allow_zero=True)

        seir_cfg = dict(cfg)
        seir_cfg.update({"S0": s0, "contact_rate": 1.0, "latent_infectivity": 0.0})
        super().__init__(seir_cfg)

        self.q = require_positive("isolation rate q", cfg["q"], allow_zero=True)
        self.deltaI = require_positive("hospitalization rate deltaI", cfg["deltaI"], allow_zero=True)
        self.gammaI = require_positive("recovery rate gammaI", cfg["gammaI"], allow_zero=True)
        self.lambda_val = require_positive("release rate lambda_val", cfg["lambda_val"], allow_zero=True)
        self.deltaH = require_positive("rate deltaH", cfg["deltaH"], allow_zero=True)
        self.alpha = require_positive("exposed isolation rate alpha", cfg["alpha"], allow_zero=True)
        self.Sq0 = sq0
        self.Eq0 = eq0
        self.H0 = h0
        self.dt = require_time_step(cfg["dt"])
        self.time: Optional[np.ndarray] = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def validate_initial_conditions(self) -> None:
        """Raise ValueError unless the seven initial compartments sum to N."""
        require_compartment_sum(
            "isolation SEIR initial conditions",
            self.N,
            {
                "S0": self.S0,
                "E0": self.E0,
                "I0": self.I0,
                "Sq0": self.Sq0,
                "Eq0": self.Eq0,
                "H0": self.H0,
                "R0": self.R0,
            },
        )

    def _initial_state(self) -> np.ndarray:
        """Initial state vector in STATE_NAMES order."""
        return np.array(
            [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0], dtype=float
        )

    def _deriv(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-compartment isolation model."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        isolate_s = self.q * s
        release_sq = self.lambda_val * sq
        isolate_e = self.alpha * e
        onset_eq = self.deltaH * eq
        hospitalise = self.deltaI * i
        recover_i = self.gamma * i
        recover_h = self.gammaI * h
        ds = -infection - isolate_s + release_sq
        de = infection - self.sigma * e - isolate_e
        di = self.sigma * e + onset_eq - hospitalise - recover_i
        dsq = isolate_s - release_sq
        deq = isolate_e - onset_eq
        dh = hospitalise - recover_h
        dr = recover_i + recover_h
        return np.array([ds, de, di, dsq, deq, dh, dr])

    def solve_ode(self) -> None:
        """Integrate the model and store daily arrays in attributes S, E, I, Sq, Eq, H, R, time."""
        self.validate_initial_conditions()
        traj = rk4_daily(self._deriv, self._initial_state(), self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the model and return all seven compartments plus time."""
        self.solve_ode()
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
