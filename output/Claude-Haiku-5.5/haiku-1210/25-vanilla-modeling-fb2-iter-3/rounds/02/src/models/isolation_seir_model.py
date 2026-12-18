"""Improved SEIR model with isolation mechanisms (seven compartments: S, E, I, Sq, Eq, H, R).

Transitions (all rates per day):
    S  -> E   beta*S*I/N          infection
    S  -> Sq  q*S*I               susceptible isolation triggered by infectious contacts
    Sq -> S   alpha*Sq            release from susceptible isolation
    E  -> I   sigma*E             end of incubation
    E  -> Eq  lambda_val*E        exposed isolation
    I  -> H   deltaI*I            hospitalization
    I  -> R   gammaI*I            recovery of infectious cases
    H  -> R   deltaH*H            discharge from hospital
    Eq -> R   gamma*Eq            recovery of isolated exposed people
A rate of 0 disables the corresponding transition. ``isolation_enabled=False``
switches off every isolation transition (q, lambda_val and alpha) for the
"before isolation" baseline.

The PRD isolation rate q=1e-6 is calibrated for a population of the order of the
Hubei population, so the default N uses that scale. At that scale the per-capita
isolation rate q*I can exceed 1 per day, so the ODE is integrated with a fine
internal step (at most 0.01 day) to keep the RK4 scheme stable and the population
conserved.
"""

from __future__ import annotations

import numpy as np

from .base import BaseModel, complete_susceptible, integrate_rk4
from .validation import ParameterValidator

INTERNAL_MAX_STEP = 0.01

DEFAULT_CONFIG = {
    "N": 58_500_000,
    "beta": 0.5,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.02,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
    "isolation_enabled": True,
}


class IsolationSEIRModel(BaseModel):
    """Seven-compartment SEIR model with susceptible, exposed and hospital states."""

    def __init__(self, config):
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        cfg = complete_susceptible(cfg, user, ("E0", "I0", "Sq0", "Eq0", "H0", "R0"))
        ParameterValidator().ensure_valid(cfg)
        super().__init__("IsolationSEIR", int(cfg["N"]), int(cfg["days"]), float(cfg["dt"]))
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
        self.isolation_enabled = bool(cfg["isolation_enabled"])
        self.q_eff = self.q if self.isolation_enabled else 0.0
        self.lambda_eff = self.lambda_val if self.isolation_enabled else 0.0
        self.alpha_eff = self.alpha if self.isolation_enabled else 0.0
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.initial_state = np.array(
            [cfg["S0"], cfg["E0"], cfg["I0"], cfg["Sq0"], cfg["Eq0"], cfg["H0"], cfg["R0"]],
            dtype=float)
        self.config = cfg
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None
        self.time = None

    def _derivative(self, state: np.ndarray) -> np.ndarray:
        s, e, i, sq, eq, h, r = state
        f_infection = self.beta * s * i / self.N
        f_iso_s = self.q_eff * s * i
        f_release_s = self.alpha_eff * sq
        f_incubation = self.sigma * e
        f_iso_e = self.lambda_eff * e
        f_hosp = self.deltaI * i
        f_recover_i = self.gammaI * i
        f_discharge = self.deltaH * h
        f_recover_eq = self.gamma * eq
        return np.array([
            -f_infection - f_iso_s + f_release_s,            # S
            f_infection - f_incubation - f_iso_e,            # E
            f_incubation - f_hosp - f_recover_i,             # I
            f_iso_s - f_release_s,                           # Sq
            f_iso_e - f_recover_eq,                          # Eq
            f_hosp - f_discharge,                            # H
            f_recover_i + f_discharge + f_recover_eq,        # R
        ])

    def solve_ode(self) -> None:
        """Integrate the model; sets attributes S, E, I, Sq, Eq, H, R and time.

        The output is sampled once per day; the internal RK4 step is at most
        INTERNAL_MAX_STEP days so that stiff isolation rates remain stable.
        """
        step = min(self.dt, INTERNAL_MAX_STEP)
        history = integrate_rk4(self._derivative, self.initial_state, self.days, step)
        self.S = history[:, 0]
        self.E = history[:, 1]
        self.I = history[:, 2]
        self.Sq = history[:, 3]
        self.Eq = history[:, 4]
        self.H = history[:, 5]
        self.R = history[:, 6]
        self.time = np.arange(self.days + 1, dtype=float)
