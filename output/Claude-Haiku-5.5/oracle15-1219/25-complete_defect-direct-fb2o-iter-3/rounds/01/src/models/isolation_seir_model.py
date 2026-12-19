"""Seven-state SEIR model with susceptible isolation, exposed isolation and hospital treatment.

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed), H (hospitalised), R.

Transitions (rates per day):
    S  -> E   beta*S*I/N         (infection)
    E  -> I   sigma*E            (incubation ends)
    I  -> R   gamma*I            (recovery at home)
    S  -> Sq  q*I*S              (susceptible isolation)
    E  -> Eq  q*I*E              (exposed isolation)
    Sq -> S   lambda_val*Sq      (release from isolation)
    Eq -> I   sigma*Eq           (isolated exposed become infectious, isolated)
    Eq -> R   alpha*Eq           (isolated exposed clear infection)
    Eq -> H   deltaH*Eq          (isolated exposed hospitalised)
    I  -> H   deltaI*I           (hospitalisation)
    H  -> R   gammaI*H           (recovery in hospital)
Isolated individuals do not transmit or get infected.
A rate of 0 disables the corresponding transition.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import numpy as np

from models.common import (check_number, check_population_split,
                           check_time_settings, integrate, merge_config)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.4,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.01,
    "deltaH": 0.005,
    "alpha": 0.01,
    "S0": 9980,
    "E0": 10,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

_STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation and hospital compartments."""

    def __init__(self, config: Optional[Mapping[str, Any]] = None) -> None:
        """Create the model and validate parameters and initial states.

        Raises:
            ValueError: on invalid parameters or initial states not summing to N.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.sigma = check_number("sigma", cfg["sigma"], minimum=0)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0)
        self.q = check_number("q", cfg["q"], minimum=0)
        self.deltaI = check_number("deltaI", cfg["deltaI"], minimum=0)
        self.gammaI = check_number("gammaI", cfg["gammaI"], minimum=0)
        self.lambda_val = check_number("lambda_val", cfg["lambda_val"], minimum=0)
        self.deltaH = check_number("deltaH", cfg["deltaH"], minimum=0)
        self.alpha = check_number("alpha", cfg["alpha"], minimum=0)
        self.S0 = check_number("S0", cfg["S0"], minimum=0)
        self.E0 = check_number("E0", cfg["E0"], minimum=0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        self.Sq0 = check_number("Sq0", cfg["Sq0"], minimum=0)
        self.Eq0 = check_number("Eq0", cfg["Eq0"], minimum=0)
        self.H0 = check_number("H0", cfg["H0"], minimum=0)
        self.R0 = check_number("R0", cfg["R0"], minimum=0)
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        check_population_split(self.N, {
            "S0": self.S0, "E0": self.E0, "I0": self.I0, "Sq0": self.Sq0,
            "Eq0": self.Eq0, "H0": self.H0, "R0": self.R0,
        })
        self.time: Optional[np.ndarray] = None
        self.S = self.E = self.I = self.Sq = None
        self.Eq = self.H = self.R = None

    def _derivative(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system (mass is conserved)."""
        s, e, i, sq, eq, h, r = y
        infection = self.beta * s * i / self.N
        s_to_sq = self.q * i * s
        e_to_eq = self.q * i * e
        sq_release = self.lambda_val * sq
        e_progress = self.sigma * e
        eq_progress = self.sigma * eq
        eq_recover = self.alpha * eq
        eq_hospital = self.deltaH * eq
        i_recover = self.gamma * i
        i_hospital = self.deltaI * i
        h_recover = self.gammaI * h

        d_s = -infection - s_to_sq + sq_release
        d_e = infection - e_progress - e_to_eq
        d_sq = s_to_sq - sq_release
        d_eq = e_to_eq - eq_progress - eq_recover - eq_hospital
        d_i = e_progress + eq_progress - i_recover - i_hospital
        d_h = i_hospital + eq_hospital - h_recover
        d_r = i_recover + h_recover + eq_recover
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self) -> None:
        """Integrate the system and set the attributes S, E, I, Sq, Eq, H, R and time.

        Each attribute is a numpy array with one value per day from day 0 to days.
        """
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        traj = integrate(self._derivative, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()
