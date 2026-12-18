"""Seven-state SEIR model with isolation of susceptible (Sq) and exposed (Eq) individuals.

States: S, E, I, Sq, Eq, H (hospital treatment), R.

Transitions (rates per day):
    S  -> E   beta * S * I / N        (infection)
    S  -> Sq  q * S * I               (isolation of susceptibles)
    E  -> I   sigma * E               (onset of infectiousness)
    E  -> Eq  q * E * I               (isolation of exposed)
    I  -> H   deltaI * I              (hospitalisation)
    I  -> R   gammaI * I              (recovery without hospitalisation)
    H  -> R   gamma * H               (recovery in hospital)
    Sq -> S   lambda_val * Sq         (release from isolation)
    Eq -> E   alpha * Eq              (release of exposed from isolation)
    Eq -> H   deltaH * Eq             (exposed-isolated cases needing hospital care)
A rate of 0 disables the corresponding transition.
"""
from __future__ import annotations

import numpy as np

from .base import EpidemicModel, integrate_daily, require_non_negative

ISOLATION_DEFAULTS = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.01,
    "alpha": 0.05,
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

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha")
INITIAL_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel(EpidemicModel):
    """Seven-state SEIR model with isolation mechanisms."""

    def __init__(self, config=None) -> None:
        cfg = dict(ISOLATION_DEFAULTS)
        cfg.update(config or {})
        self.N = float(cfg["N"])
        if self.N <= 0:
            raise ValueError(f"total population N must be positive, got {self.N}")
        for key in RATE_KEYS:
            setattr(self, key, require_non_negative(key, cfg[key]))
        self.initial_state = np.array(
            [require_non_negative(key, cfg[key]) for key in INITIAL_KEYS], dtype=float
        )
        total = float(self.initial_state.sum())
        if abs(total - self.N) > 1e-6 * self.N:
            raise ValueError(
                f"sum of initial states = {total} must equal N = {self.N}"
            )
        super().__init__("IsolationSEIR", cfg["days"], cfg["dt"])

        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        s, e, i, sq, eq, h, _ = y
        infection = self.beta * s * i / self.N
        isolate_s = self.q * s * i
        isolate_e = self.q * e * i
        e_to_i = self.sigma * e
        i_to_h = self.deltaI * i
        i_to_r = self.gammaI * i
        h_to_r = self.gamma * h
        sq_release = self.lambda_val * sq
        eq_release = self.alpha * eq
        eq_to_h = self.deltaH * eq

        d_s = -infection - isolate_s + sq_release
        d_e = infection - e_to_i - isolate_e + eq_release
        d_i = e_to_i - i_to_h - i_to_r
        d_sq = isolate_s - sq_release
        d_eq = isolate_e - eq_release - eq_to_h
        d_h = i_to_h + eq_to_h - h_to_r
        d_r = i_to_r + h_to_r
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self) -> None:
        """Integrate the model and set the attributes S, E, I, Sq, Eq, H, R and time."""
        traj = integrate_daily(self._rhs, self.initial_state, self.simulation_days, self.time_step)
        self.time = np.arange(self.simulation_days + 1, dtype=float)
        columns = traj.T.copy()
        self.S, self.E, self.I, self.Sq, self.Eq, self.H, self.R = columns
