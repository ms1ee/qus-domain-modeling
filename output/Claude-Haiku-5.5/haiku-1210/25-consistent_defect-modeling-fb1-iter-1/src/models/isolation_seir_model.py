"""Seven-state SEIR model with isolation and hospital treatment.

States (per individual counts): S, E, I, R, Sq (isolated susceptible),
Eq (isolated exposed), H (hospitalized).

Transitions and per-day rates:

    S  -> E   beta * S * I / N         (infection)
    S  -> Sq  q * S                    (susceptible isolation)
    Sq -> S   deltaH * Sq              (release from isolation)
    E  -> I   sigma * E                (onset of infectiousness)
    E  -> Eq  lambda_val * E           (exposed isolation)
    Eq -> I   alpha * Eq               (isolated exposed become infectious)
    I  -> H   deltaI * I               (hospitalization)
    I  -> R   gamma * I                (recovery at home/community)
    H  -> R   gammaI * H               (recovery in hospital)

A rate of 0 disables the corresponding transition.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from .numerics import integrate_daily
from .validation import (check_compartments, check_population, check_rate,
                         check_time, is_number, merge_config, raise_on_errors)

RATE_NAMES = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
              "lambda_val", "deltaH", "alpha")

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 58500000,
    "beta": 0.25,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.02,
    "alpha": 0.05,
    "S0": None,          # None -> N minus the other initial compartments
    "E0": 2000,
    "I0": 1000,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


class IsolationSEIRModel:
    """SEIR model extended with susceptible and exposed isolation and hospitalization."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Create and validate the model.

        Args:
            config: Optional overrides of DEFAULT_CONFIG.

        Raises:
            ValueError: If a rate is negative, a time setting is invalid or
                the initial compartments do not sum to N.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        others = {k: cfg[k] for k in ("E0", "I0", "Sq0", "Eq0", "H0", "R0")}
        if (cfg["S0"] is None and is_number(cfg["N"])
                and all(is_number(v) for v in others.values())):
            cfg["S0"] = cfg["N"] - sum(others.values())

        errors = check_population(cfg["N"]) + check_time(cfg["days"], cfg["dt"])
        for name in RATE_NAMES:
            errors += check_rate(name, cfg[name])
        errors += check_compartments(cfg["N"], {"S0": cfg["S0"], **others})
        raise_on_errors(errors)

        self.config = cfg
        self.N = int(cfg["N"])
        for name in RATE_NAMES:
            setattr(self, name, float(cfg[name]))
        self.S0 = float(cfg["S0"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.Sq0 = float(cfg["Sq0"])
        self.Eq0 = float(cfg["Eq0"])
        self.H0 = float(cfg["H0"])
        self.R0_initial = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        # Result arrays, filled by solve_ode().
        self.time = None
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side for the state [S, E, I, R, Sq, Eq, H]."""
        S, E, I, _, Sq, Eq, H = y
        infection = self.beta * S * I / self.N
        iso_s = self.q * S
        rel_s = self.deltaH * Sq
        progression = self.sigma * E
        iso_e = self.lambda_val * E
        rel_e = self.alpha * Eq
        hospitalization = self.deltaI * I
        recovery_i = self.gamma * I
        recovery_h = self.gammaI * H
        return np.array([
            -infection - iso_s + rel_s,                      # dS
            infection - progression - iso_e,                 # dE
            progression + rel_e - hospitalization - recovery_i,  # dI
            recovery_i + recovery_h,                         # dR
            iso_s - rel_s,                                   # dSq
            iso_e - rel_e,                                   # dEq
            hospitalization - recovery_h,                    # dH
        ])

    def solve_ode(self) -> None:
        """Integrate the model and set the arrays S, E, I, Sq, Eq, H, R and time."""
        y0 = [self.S0, self.E0, self.I0, self.R0_initial,
              self.Sq0, self.Eq0, self.H0]
        traj = integrate_daily(self._rhs, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.R = traj[:, 3]
        self.Sq = traj[:, 4]
        self.Eq = traj[:, 5]
        self.H = traj[:, 6]

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Solve the model and return all state arrays keyed by name."""
        self.solve_ode()
        return {"time": self.time, "S": self.S, "E": self.E, "I": self.I,
                "R": self.R, "Sq": self.Sq, "Eq": self.Eq, "H": self.H}
