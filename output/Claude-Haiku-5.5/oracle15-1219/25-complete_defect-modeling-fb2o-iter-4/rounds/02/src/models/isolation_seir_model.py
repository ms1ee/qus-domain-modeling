"""Seven-state SEIR model with isolation and hospital treatment.

States: S (susceptible), E (exposed), I (infectious), Sq (isolated susceptible),
Eq (isolated exposed), H (hospitalised), R (removed).

Transitions (per-day rates):
    S  -> E   : beta * S * I / N         (infection)
    S  -> Sq  : q * S * I                (isolation of susceptibles)
    Sq -> S   : alpha * Sq               (release from isolation)
    E  -> I   : sigma * E                (end of incubation)
    E  -> Eq  : lambda_val * E           (isolation of exposed)
    Eq -> H   : deltaH * Eq              (hospitalisation of isolated exposed)
    I  -> H   : deltaI * I               (hospitalisation of infectious)
    I  -> R   : gamma * I                (recovery)
    H  -> R   : gammaI * H               (recovery in hospital)
A rate of zero disables the corresponding transition.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.base_model import EpidemicModel


class IsolationSEIRModel(EpidemicModel):
    """SEIR model extended with isolation and hospital compartments."""

    STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

    DEFAULTS: Dict[str, Any] = {
        "N": 10000,
        "beta": 0.3,
        "sigma": 0.1,
        "gamma": 0.1,
        "q": 1e-6,
        "deltaI": 0.13,
        "gammaI": 0.007,
        "lambda_val": 0.05,
        "deltaH": 0.1,
        "alpha": 0.02,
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

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(self.DEFAULTS)
        cfg.update(config or {})
        super().__init__("IsolationSEIR", cfg["N"], cfg["days"], cfg["dt"])
        self.beta = self.check_rate("beta", cfg["beta"])
        self.sigma = self.check_rate("sigma", cfg["sigma"])
        self.gamma = self.check_rate("gamma", cfg["gamma"])
        self.q = self.check_rate("q", cfg["q"], allow_zero=True)
        self.deltaI = self.check_rate("deltaI", cfg["deltaI"], allow_zero=True)
        self.gammaI = self.check_rate("gammaI", cfg["gammaI"], allow_zero=True)
        self.lambda_val = self.check_rate("lambda_val", cfg["lambda_val"], allow_zero=True)
        self.deltaH = self.check_rate("deltaH", cfg["deltaH"], allow_zero=True)
        self.alpha = self.check_rate("alpha", cfg["alpha"], allow_zero=True)

        initial_keys = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")
        initial_values = [self.to_float(key, cfg[key]) for key in initial_keys]
        self.initial_conditions = np.array(initial_values, dtype=float)
        self.check_initial_conditions(dict(zip(self.STATE_NAMES, initial_values)), self.population_size)

        # Results, populated by solve_ode().
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None
        self.time = None

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        n = self.population_size
        infection = self.beta * s * i / n
        to_quarantine = self.q * s * i
        release = self.alpha * sq
        exposed_isolation = self.lambda_val * e
        exposed_hospital = self.deltaH * eq
        progression = self.sigma * e
        hospitalisation = self.deltaI * i
        recovery = self.gamma * i
        hospital_recovery = self.gammaI * h

        ds = -infection - to_quarantine + release
        de = infection - progression - exposed_isolation
        dsq = to_quarantine - release
        di = progression - hospitalisation - recovery
        deq = exposed_isolation - exposed_hospital
        dh = hospitalisation + exposed_hospital - hospital_recovery
        dr = recovery + hospital_recovery
        return np.array([ds, de, di, dsq, deq, dh, dr])

    def solve_ode(self) -> None:
        """Integrate the system and store the daily states as attributes.

        After the call, ``S, E, I, Sq, Eq, H, R`` and ``time`` are numpy arrays
        with one value per day from day 0 to day ``simulation_days``.
        """
        trajectory = self.rk4_integrate(self._derivatives, self.initial_conditions)
        self.S = trajectory[:, 0].copy()
        self.E = trajectory[:, 1].copy()
        self.I = trajectory[:, 2].copy()
        self.Sq = trajectory[:, 3].copy()
        self.Eq = trajectory[:, 4].copy()
        self.H = trajectory[:, 5].copy()
        self.R = trajectory[:, 6].copy()
        self.time = np.arange(self.simulation_days + 1, dtype=float)

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Solve the model and return all compartments as a dictionary."""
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
