"""Seven-state SEIR model with isolation and hospital treatment.

States: S, E, I, R, Sq (isolated susceptible), Eq (isolated exposed), H (hospitalised).

Transitions (rates per day):
    S  -> E   beta * S * I / N         infection
    S  -> Sq  q * S                    susceptible isolation
    Sq -> S   lambda_val * Sq          release from isolation
    E  -> I   sigma * E                onset of infectiousness
    E  -> Eq  alpha * E                exposed isolation
    Eq -> H   deltaH * Eq              isolated exposed hospitalised
    I  -> R   gamma * I                recovery
    I  -> H   deltaI * I               hospitalisation of infectious
    H  -> R   gammaI * H               recovery in hospital

A rate of 0 disables the corresponding transition.
"""

from __future__ import annotations

import numpy as np

from models.base import EpidemicModel, merge_config, rk4_integrate
from validation import ParameterValidator, raise_on_errors

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.5,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 0.000001,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.02,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": 9989,
    "E0": 1,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

STATE_ORDER = ("S", "E", "I", "R", "Sq", "Eq", "H")


class IsolationSEIRModel(EpidemicModel):
    """Seven-state isolation SEIR model solved with RK4."""

    def __init__(self, config=None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        validator = ParameterValidator()
        errors = validator.validate_config(
            cfg,
            rate_bounds={
                "beta": 1.0,
                "sigma": 1.0,
                "gamma": 1.0,
                "q": 1.0,
                "deltaI": 1.0,
                "gammaI": 1.0,
                "lambda_val": 1.0,
                "deltaH": 1.0,
                "alpha": 1.0,
            },
            compartments=("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0"),
        )
        raise_on_errors("isolation SEIR", errors)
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
        self.initial_state = np.array(
            [cfg["S0"], cfg["E0"], cfg["I0"], cfg["R0"], cfg["Sq0"], cfg["Eq0"], cfg["H0"]],
            dtype=float,
        )
        # Filled by solve_ode()
        self.S = None
        self.E = None
        self.I = None
        self.Sq = None
        self.Eq = None
        self.H = None
        self.R = None
        self.time = None

    def solve_ode(self) -> None:
        """Integrate the seven-state system; sets arrays S, E, I, Sq, Eq, H, R and time."""
        N = float(self.N)
        beta, sigma, gamma = self.beta, self.sigma, self.gamma
        q, delta_i, gamma_i = self.q, self.deltaI, self.gammaI
        lam, delta_h, alpha = self.lambda_val, self.deltaH, self.alpha

        def rhs(y: np.ndarray) -> np.ndarray:
            s, e, i, r, sq, eq, h = y
            infection = beta * s * i / N
            q_flow = q * s
            release = lam * sq
            d_s = -infection - q_flow + release
            d_e = infection - (sigma + alpha) * e
            d_i = sigma * e - (gamma + delta_i) * i
            d_r = gamma * i + gamma_i * h
            d_sq = q_flow - release
            d_eq = alpha * e - delta_h * eq
            d_h = delta_i * i + delta_h * eq - gamma_i * h
            return np.array([d_s, d_e, d_i, d_r, d_sq, d_eq, d_h])

        traj = rk4_integrate(rhs, self.initial_state, self.simulation_days, self.time_step)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.R = traj[:, 3].copy()
        self.Sq = traj[:, 4].copy()
        self.Eq = traj[:, 5].copy()
        self.H = traj[:, 6].copy()
        self.time = self.time_axis()
