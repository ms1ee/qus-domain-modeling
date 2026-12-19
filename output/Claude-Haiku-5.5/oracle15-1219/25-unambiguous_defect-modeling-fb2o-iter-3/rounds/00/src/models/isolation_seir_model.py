"""Seven-compartment SEIR model with susceptible and exposed isolation.

Compartments: S, E, I, Sq (isolated susceptible), Eq (isolated exposed),
H (hospitalised) and R (removed).

Transitions and rates:
    S  -> E   beta*S*I/N     infection
    E  -> I   sigma*E        onset of infectiousness
    S  -> Sq  q*S            susceptible isolation
    Sq -> S   alpha*Sq       release from isolation
    E  -> Eq  lambda*E       exposed isolation
    Eq -> H   deltaH*Eq      isolated exposed individuals hospitalised
    I  -> H   deltaI*I       hospitalisation of infectious individuals
    I  -> R   gamma*I        natural recovery
    H  -> R   gammaI*H       recovery of hospitalised patients
A rate of 0 disables the corresponding transition.
"""
from __future__ import annotations

import numpy as np

from models.base_model import (
    EpidemicModel,
    integrate_ode,
    merge_config,
    resolve_susceptible,
    validate_non_negative,
    validate_positive,
)

# Default parameters (PRD section 2.3); q, deltaI, gammaI take the PRD values.
ISOLATION_DEFAULTS = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.1,
    "deltaH": 0.05,
    "alpha": 0.05,
    "S0": None,  # None -> derived so that all compartments sum to N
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


class IsolationSEIRModel(EpidemicModel):
    """SEIR model extended with isolation and hospital compartments."""

    def __init__(self, config) -> None:
        cfg = merge_config(ISOLATION_DEFAULTS, config)
        super().__init__("IsolationSEIR", cfg["days"], cfg["N"], cfg["dt"])
        self.beta = validate_non_negative(cfg["beta"], "beta")
        self.sigma = validate_positive(cfg["sigma"], "sigma")
        self.gamma = validate_non_negative(cfg["gamma"], "gamma")
        self.q = validate_non_negative(cfg["q"], "q")
        self.deltaI = validate_non_negative(cfg["deltaI"], "deltaI")
        self.gammaI = validate_non_negative(cfg["gammaI"], "gammaI")
        self.lambda_val = validate_non_negative(cfg["lambda_val"], "lambda_val")
        self.deltaH = validate_non_negative(cfg["deltaH"], "deltaH")
        self.alpha = validate_non_negative(cfg["alpha"], "alpha")
        self.E0 = validate_non_negative(cfg["E0"], "E0")
        self.I0 = validate_non_negative(cfg["I0"], "I0")
        self.Sq0 = validate_non_negative(cfg["Sq0"], "Sq0")
        self.Eq0 = validate_non_negative(cfg["Eq0"], "Eq0")
        self.H0 = validate_non_negative(cfg["H0"], "H0")
        self.R0 = validate_non_negative(cfg["R0"], "R0")
        self.S0 = resolve_susceptible(cfg["S0"], self.N, {
            "E0": self.E0, "I0": self.I0, "Sq0": self.Sq0,
            "Eq0": self.Eq0, "H0": self.H0, "R0": self.R0})
        self.state_count = len(STATE_NAMES)
        # Filled by solve_ode().
        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-compartment system."""
        s, e, i, sq, eq, h, rec = y
        t_se = self.beta * s * i / self.N   # S -> E
        t_ei = self.sigma * e               # E -> I
        t_s_sq = self.q * s                 # S -> Sq
        t_sq_s = self.alpha * sq            # Sq -> S
        t_e_eq = self.lambda_val * e        # E -> Eq
        t_eq_h = self.deltaH * eq           # Eq -> H
        t_ih = self.deltaI * i              # I -> H
        t_ir = self.gamma * i               # I -> R
        t_hr = self.gammaI * h              # H -> R
        return np.array([
            -t_se - t_s_sq + t_sq_s,        # dS
            t_se - t_ei - t_e_eq,           # dE
            t_ei - t_ih - t_ir,             # dI
            t_s_sq - t_sq_s,                # dSq
            t_e_eq - t_eq_h,                # dEq
            t_eq_h + t_ih - t_hr,           # dH
            t_ir + t_hr,                    # dR
        ])

    def _initial_vector(self) -> list:
        """Initial state in the order of STATE_NAMES."""
        return [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]

    def solve_ode(self) -> None:
        """Integrate the model; sets attributes S, E, I, Sq, Eq, H, R and time."""
        traj = integrate_ode(self._derivative, self._initial_vector(),
                             self.days, self.dt)
        self.time = self.time_axis()
        (self.S, self.E, self.I, self.Sq,
         self.Eq, self.H, self.R) = [traj[:, k].copy() for k in range(self.state_count)]
