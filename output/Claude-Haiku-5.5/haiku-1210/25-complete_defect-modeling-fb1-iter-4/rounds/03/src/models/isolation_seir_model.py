"""Seven-compartment SEIR model with isolation and hospital treatment.

Compartments: S, E, I, Sq (susceptible in isolation), Eq (exposed in
isolation), H (hospitalised) and R.

Transitions (rate * compartment):
    S  -> E   beta * S * I / N    infection
    S  -> Sq  q * S               isolation of susceptibles
    Sq -> S   alpha * Sq          release from isolation
    E  -> I   sigma * E           progression to infectious
    E  -> Eq  lambda_val * E      exposed isolation
    Eq -> H   deltaH * Eq         hospitalisation of isolated exposed
    I  -> H   deltaI * I          hospitalisation of infectious
    I  -> R   gamma * I           recovery
    H  -> R   gammaI * H          recovery in hospital

A rate of zero disables the corresponding transition.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.base import (
    as_nonnegative,
    as_positive,
    as_positive_int,
    check_initial_sum,
    check_time_step,
    merge_config,
    resolve_susceptible,
    rk4_integrate,
)

# PRD: q=0.000001, deltaI=0.13, gammaI=0.007, 70 days. Other rates chosen as defaults.
DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.2,
    "deltaH": 0.05,
    "alpha": 0.01,
    "S0": None,  # None -> N minus the other initial compartments
    "E0": 10,
    "I0": 5,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}


def no_isolation_config(config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Return a copy of ``config`` with every isolation-related transition disabled.

    Used as the baseline for the isolation comparison chart.
    """
    cfg = merge_config(DEFAULT_CONFIG, config)
    cfg.update({"q": 0.0, "lambda_val": 0.0, "deltaH": 0.0, "alpha": 0.0})
    return cfg


class IsolationSEIRModel:
    """SEIR model extended with isolation (Sq, Eq) and hospital (H) compartments."""

    STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Create the model.

        Args:
            config: optional dict with the keys listed in DEFAULT_CONFIG.

        Raises:
            ValueError: if any parameter is invalid or the initial compartments
                do not add up to N.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.name = "IsolationSEIR"
        self.N = as_positive_int("N", cfg["N"])
        self.beta = as_nonnegative("beta", cfg["beta"])
        self.sigma = as_nonnegative("sigma", cfg["sigma"])
        self.gamma = as_nonnegative("gamma", cfg["gamma"])
        self.q = as_nonnegative("q", cfg["q"])
        self.deltaI = as_nonnegative("deltaI", cfg["deltaI"])
        self.gammaI = as_nonnegative("gammaI", cfg["gammaI"])
        self.lambda_val = as_nonnegative("lambda_val", cfg["lambda_val"])
        self.deltaH = as_nonnegative("deltaH", cfg["deltaH"])
        self.alpha = as_nonnegative("alpha", cfg["alpha"])
        self.E0 = as_nonnegative("E0", cfg["E0"])
        self.I0 = as_nonnegative("I0", cfg["I0"])
        self.Sq0 = as_nonnegative("Sq0", cfg["Sq0"])
        self.Eq0 = as_nonnegative("Eq0", cfg["Eq0"])
        self.H0 = as_nonnegative("H0", cfg["H0"])
        self.R0 = as_nonnegative("R0", cfg["R0"])
        self.S0 = resolve_susceptible(cfg, self.N, ["E0", "I0", "Sq0", "Eq0", "H0", "R0"])
        self.days = as_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        check_initial_sum(
            {
                "S0": self.S0,
                "E0": self.E0,
                "I0": self.I0,
                "Sq0": self.Sq0,
                "Eq0": self.Eq0,
                "H0": self.H0,
                "R0": self.R0,
            },
            self.N,
        )
        self.initial_state = [
            self.S0,
            self.E0,
            self.I0,
            self.Sq0,
            self.Eq0,
            self.H0,
            self.R0,
        ]
        # Populated by solve_ode()
        self.time: Optional[np.ndarray] = None
        self.S: Optional[np.ndarray] = None
        self.E: Optional[np.ndarray] = None
        self.I: Optional[np.ndarray] = None
        self.Sq: Optional[np.ndarray] = None
        self.Eq: Optional[np.ndarray] = None
        self.H: Optional[np.ndarray] = None
        self.R: Optional[np.ndarray] = None

    def _derivatives(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-compartment system."""
        s_val, e_val, i_val, sq_val, eq_val, h_val, _ = y
        infection = self.beta * s_val * i_val / self.N
        quarantine_s = self.q * s_val
        release_s = self.alpha * sq_val
        progression = self.sigma * e_val
        exposed_isolation = self.lambda_val * e_val
        hospital_from_eq = self.deltaH * eq_val
        hospital_from_i = self.deltaI * i_val
        recovery_i = self.gamma * i_val
        recovery_h = self.gammaI * h_val

        d_s = -infection - quarantine_s + release_s
        d_e = infection - progression - exposed_isolation
        d_i = progression - hospital_from_i - recovery_i
        d_sq = quarantine_s - release_s
        d_eq = exposed_isolation - hospital_from_eq
        d_h = hospital_from_i + hospital_from_eq - recovery_h
        d_r = recovery_i + recovery_h
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self) -> None:
        """Integrate the model and store every compartment as a daily array.

        Sets the attributes time, S, E, I, Sq, Eq, H and R.
        """
        trajectory = rk4_integrate(self._derivatives, self.initial_state, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = trajectory[:, 0].copy()
        self.E = trajectory[:, 1].copy()
        self.I = trajectory[:, 2].copy()
        self.Sq = trajectory[:, 3].copy()
        self.Eq = trajectory[:, 4].copy()
        self.H = trajectory[:, 5].copy()
        self.R = trajectory[:, 6].copy()

    def total_population(self) -> np.ndarray:
        """Return the sum of all compartments each day (should stay equal to N).

        Raises:
            ValueError: if solve_ode() has not been called yet.
        """
        if self.S is None:
            raise ValueError("solve_ode() must be called before total_population()")
        return self.S + self.E + self.I + self.Sq + self.Eq + self.H + self.R
