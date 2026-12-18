"""Seven-state SEIR model with isolation (Sq, Eq) and hospital (H) states.

States: S, E, I, Sq (isolated susceptibles), Eq (isolated exposed), H
(hospitalised infectious) and R.

Flows (all rates per day):
    S  -> E   beta * S * I / N      (infection by infectious individuals)
    S  -> Sq  q * S                 (isolation of susceptibles)
    Sq -> S   alpha * Sq            (release from isolation)
    E  -> I   sigma * E             (end of incubation)
    E  -> Eq  lambda_val * E        (isolation of exposed individuals)
    Eq -> I   sigma * Eq            (isolated exposed progress, no transmission)
    I  -> H   deltaI * I            (hospitalisation)
    I  -> R   gammaI * I            (recovery without hospitalisation)
    H  -> R   deltaH * H            (recovery in hospital)

A rate of zero disables the corresponding flow. Isolated and hospitalised
individuals do not transmit the disease.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import numpy as np

from .base import EpidemicModel, merge_config, to_float

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.007,       # general recovery rate; kept for interface compatibility
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.02,
    "S0": None,           # defaults to N - E0 - I0 - Sq0 - Eq0 - H0 - R0 (= 9990 with N=10000)
    "E0": 5,
    "I0": 5,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel(EpidemicModel):
    """Isolation-enhanced SEIR model solved as an ODE system."""

    def __init__(self, config: Optional[Mapping[str, Any]] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        super().__init__("IsolationSEIR", cfg["N"], cfg["days"], cfg["dt"])
        self.beta = to_float(cfg["beta"], "beta", minimum=0.0)
        self.sigma = to_float(cfg["sigma"], "sigma", minimum=0.0)
        self.gamma = to_float(cfg["gamma"], "gamma", minimum=0.0)
        self.q = to_float(cfg["q"], "q", minimum=0.0)
        self.deltaI = to_float(cfg["deltaI"], "deltaI", minimum=0.0)
        self.gammaI = to_float(cfg["gammaI"], "gammaI", minimum=0.0)
        self.lambda_val = to_float(cfg["lambda_val"], "lambda_val", minimum=0.0)
        self.deltaH = to_float(cfg["deltaH"], "deltaH", minimum=0.0)
        self.alpha = to_float(cfg["alpha"], "alpha", minimum=0.0)

        others = {
            "E0": to_float(cfg["E0"], "E0", minimum=0.0),
            "I0": to_float(cfg["I0"], "I0", minimum=0.0),
            "Sq0": to_float(cfg["Sq0"], "Sq0", minimum=0.0),
            "Eq0": to_float(cfg["Eq0"], "Eq0", minimum=0.0),
            "H0": to_float(cfg["H0"], "H0", minimum=0.0),
            "R0": to_float(cfg["R0"], "R0", minimum=0.0),
        }
        if cfg["S0"] is None:
            s0 = self.N - sum(others.values())
        else:
            s0 = to_float(cfg["S0"], "S0", minimum=0.0)
        self.initial_state = np.array(
            [s0, others["E0"], others["I0"], others["Sq0"], others["Eq0"], others["H0"], others["R0"]],
            dtype=float,
        )
        total = float(self.initial_state.sum())
        if abs(total - self.N) > 1e-6 * max(1.0, self.N):
            raise ValueError(f"initial states must sum to N ({total} != {self.N})")
        if np.any(self.initial_state < 0):
            raise ValueError("initial states must be non-negative")
        # Solution attributes, filled by solve_ode()
        self.time: Optional[np.ndarray] = None
        self.S: Optional[np.ndarray] = None
        self.E: Optional[np.ndarray] = None
        self.I: Optional[np.ndarray] = None
        self.Sq: Optional[np.ndarray] = None
        self.Eq: Optional[np.ndarray] = None
        self.H: Optional[np.ndarray] = None
        self.R: Optional[np.ndarray] = None

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        s, e, i, sq, eq, h, _ = y
        infection = self.beta * s * i / self.N
        to_isolation_s = self.q * s
        from_isolation_s = self.alpha * sq
        e_to_i = self.sigma * e
        e_to_eq = self.lambda_val * e
        eq_to_i = self.sigma * eq
        i_to_h = self.deltaI * i
        i_to_r = self.gammaI * i
        h_to_r = self.deltaH * h

        ds = -infection - to_isolation_s + from_isolation_s
        de = infection - e_to_i - e_to_eq
        di = e_to_i + eq_to_i - i_to_h - i_to_r
        dsq = to_isolation_s - from_isolation_s
        deq = e_to_eq - eq_to_i
        dh = i_to_h - h_to_r
        dr = i_to_r + h_to_r
        return np.array([ds, de, di, dsq, deq, dh, dr])

    def solve_ode(self) -> None:
        """Integrate the seven-state system and store daily values in attributes
        S, E, I, Sq, Eq, H, R (and the day index in ``time``)."""
        y = self._integrate(self._rhs, self.initial_state)
        self.time = self._time_axis()
        for index, name in enumerate(STATE_NAMES):
            setattr(self, name, y[:, index].copy())
