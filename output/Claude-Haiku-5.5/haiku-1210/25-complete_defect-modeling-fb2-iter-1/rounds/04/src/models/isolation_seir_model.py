"""Seven-state SEIR model with isolation and hospitalisation (PRD 2.3).

States: S (susceptible), E (exposed), I (infectious), Sq (susceptible in isolation),
Eq (exposed in isolation), H (hospitalised), R (removed).

Transitions (rates per day):
    S  -> E   beta*S*I/N           infection
    S  -> Sq  q*S                  susceptible isolation
    Sq -> S   lambda_val*Sq        release from isolation
    E  -> I   sigma*E              onset of infectiousness
    E  -> Eq  alpha*E              exposed isolation
    Eq -> E   lambda_val*Eq        release of exposed individuals
    Eq -> R   gamma*Eq             recovery while isolated
    I  -> H   deltaI*I             hospitalisation
    I  -> R   gammaI*I             recovery
    H  -> R   deltaH*H             recovery in hospital
A rate of zero disables the corresponding transition.
"""

from __future__ import annotations

import logging

import numpy as np

from models.base import Model, check_non_negative, check_positive

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000.0,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.1,
    "S0": 9999.0,
    "E0": 0.0,
    "I0": 1.0,
    "Sq0": 0.0,
    "Eq0": 0.0,
    "H0": 0.0,
    "R0": 0.0,
    "days": 70,
    "dt": 1.0,
}

_STATE_ORDER = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel(Model):
    """SEIR model extended with susceptible and exposed isolation and hospital treatment."""

    def __init__(self, config=None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(dict(config or {}))
        super().__init__("IsolationSEIR", cfg["days"], cfg["dt"])
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.q = check_non_negative("q", cfg["q"])
        self.deltaI = check_non_negative("deltaI", cfg["deltaI"])
        self.gammaI = check_non_negative("gammaI", cfg["gammaI"])
        self.lambda_val = check_non_negative("lambda_val", cfg["lambda_val"])
        self.deltaH = check_non_negative("deltaH", cfg["deltaH"])
        self.alpha = check_non_negative("alpha", cfg["alpha"])

        self._initial = np.array(
            [
                check_non_negative("S0", cfg["S0"]),
                check_non_negative("E0", cfg["E0"]),
                check_non_negative("I0", cfg["I0"]),
                check_non_negative("Sq0", cfg["Sq0"]),
                check_non_negative("Eq0", cfg["Eq0"]),
                check_non_negative("H0", cfg["H0"]),
                check_non_negative("R0", cfg["R0"]),
            ],
            dtype=float,
        )
        total = float(self._initial.sum())
        if abs(total - self.N) > 1e-6 * self.N:
            raise ValueError(f"initial compartments must sum to N ({self.N}), got {total}")

        # Named aliases used by the PRD's parameter description.
        self.isolation_rate = self.q
        self.hospitalization_rate = self.deltaI
        self.recovery_rate_I = self.gammaI

        # Populated by solve_ode().
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self.solution = None

    def _rhs(self, state: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, _ = state
        infection = self.beta * s * i / self.N
        d_s = -infection - self.q * s + self.lambda_val * sq
        d_e = infection - (self.sigma + self.alpha) * e + self.lambda_val * eq
        d_i = self.sigma * e - (self.deltaI + self.gammaI) * i
        d_sq = self.q * s - self.lambda_val * sq
        d_eq = self.alpha * e - (self.lambda_val + self.gamma) * eq
        d_h = self.deltaI * i - self.deltaH * h
        d_r = self.gammaI * i + self.deltaH * h + self.gamma * eq
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self) -> None:
        """Integrate the system and set attributes S, E, I, Sq, Eq, H, R (one value per day)."""
        logger.info("Solving isolation SEIR model for %d days", self.simulation_days)
        history = self.integrate(self._rhs, self._initial)
        self.solution = history
        self.S = history[:, 0].copy()
        self.E = history[:, 1].copy()
        self.I = history[:, 2].copy()
        self.Sq = history[:, 3].copy()
        self.Eq = history[:, 4].copy()
        self.H = history[:, 5].copy()
        self.R = history[:, 6].copy()
