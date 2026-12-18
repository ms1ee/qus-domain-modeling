"""Seven-state SEIR model with isolation (S, E, I, Sq, Eq, H, R).

Compartments:
    S  susceptible            Sq  susceptible in isolation
    E  exposed (latent)       Eq  exposed in isolation
    I  infectious             H   hospitalised
    R  recovered

Transitions (rates are per day):
    S  -> E    beta * S * I / N         infection
    E  -> I    sigma * E                onset of infectiousness
    I  -> R    gammaI * I               recovery without hospitalisation
    I  -> H    deltaI * I               hospitalisation
    H  -> R    gamma * H                recovery in hospital
    S  -> Sq   q * S                    isolation of susceptibles
    Sq -> S    lambda_val * Sq          release from isolation
    E  -> Eq   q * E                    isolation of exposed
    Eq -> E    alpha * Eq               release of isolated exposed
    Eq -> H    deltaH * Eq              isolated exposed developing symptoms
A rate of 0 disables the corresponding transition.
"""
from __future__ import annotations

import numpy as np

from models.base import integrate_rk4
from models.validation import ParameterValidator, raise_if_invalid

DEFAULT_CONFIG = {
    "N": 58500000,
    "beta": 0.4,
    "sigma": 0.2,
    "gamma": 0.02,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.05,
    "alpha": 0.1,
    "S0": None,       # None -> computed from N and the other compartments
    "E0": 50,
    "I0": 50,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 0.1,
}

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")
COMPARTMENT_KEYS = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation and hospitalisation."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        if cfg["S0"] is None:
            cfg["S0"] = cfg["N"] - sum(cfg[k] for k in COMPARTMENT_KEYS if k != "S0")
        errors = ParameterValidator().validate(
            cfg, rate_keys=RATE_KEYS, compartment_keys=COMPARTMENT_KEYS)
        raise_if_invalid(errors)

        self.config = cfg
        self.name = "IsolationSEIR"
        self.N = cfg["N"]
        for key in RATE_KEYS + COMPARTMENT_KEYS:
            setattr(self, key, float(cfg[key]))
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.simulation_days = self.days

        self.time = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N
        e_to_i = self.sigma * E
        i_to_r = self.gammaI * I
        i_to_h = self.deltaI * I
        h_to_r = self.gamma * H
        s_to_sq = self.q * S
        sq_to_s = self.lambda_val * Sq
        e_to_eq = self.q * E
        eq_to_e = self.alpha * Eq
        eq_to_h = self.deltaH * Eq

        dS = -infection - s_to_sq + sq_to_s
        dE = infection - e_to_i - e_to_eq + eq_to_e
        dI = e_to_i - i_to_r - i_to_h
        dSq = s_to_sq - sq_to_s
        dEq = e_to_eq - eq_to_e - eq_to_h
        dH = i_to_h + eq_to_h - h_to_r
        dR = i_to_r + h_to_r
        return np.array([dS, dE, dI, dSq, dEq, dH, dR])

    def solve_ode(self) -> None:
        """Integrate the model and set the attributes S, E, I, Sq, Eq, H, R and time."""
        y0 = [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]
        traj = integrate_rk4(self._rhs, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.Sq = traj[:, 3]
        self.Eq = traj[:, 4]
        self.H = traj[:, 5]
        self.R = traj[:, 6]

    @property
    def results(self) -> dict:
        """Result arrays as a dictionary (requires solve_ode() to have been called)."""
        if self.time is None:
            raise RuntimeError("solve_ode() must be called before reading results")
        return {"time": self.time, "S": self.S, "E": self.E, "I": self.I,
                "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R}
