"""Improved SEIR model with isolation (Sq, Eq) and hospital treatment (H).

State vector order: S, E, I, R, Sq, Eq, H.
Transition channels (rates per day):
    S -> E   beta * r * S * I / N        (infection)
    E -> I   sigma * E                   (progression)
    I -> R   gamma * I                   (recovery)
    S -> Sq  q * S * I                   (susceptible isolation)
    Sq -> S  lambda_val * Sq             (release from isolation)
    E -> Eq  alpha * E                   (exposed isolation)
    Eq -> H  deltaH * Eq                 (exposed isolated become hospitalized)
    I -> H   deltaI * I                  (hospitalization)
    H -> R   gammaI * H                  (recovery in hospital)
A rate of 0 disables the corresponding transition.
"""
from __future__ import annotations

import numpy as np

from .common import (check_compartments, check_days, check_dt, check_number,
                     integrate_fixed_step, merge_config)

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 10.0,
    "q": 1e-6, "deltaI": 0.13, "gammaI": 0.007, "lambda_val": 0.05,
    "deltaH": 0.1, "alpha": 0.2, "S0": 9990, "E0": 5, "I0": 5,
    "Sq0": 0, "Eq0": 0, "H0": 0, "R0": 0, "days": 70, "dt": 0.1,
}


class IsolationSEIRModel:
    """Seven-compartment SEIR model with isolation and hospitalization."""

    TRANSITION_COUNT = 9

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_number("N", cfg["N"], minimum=0.0, strict=True)
        self.beta = check_number("beta", cfg["beta"])
        self.sigma = check_number("sigma", cfg["sigma"])
        self.gamma = check_number("gamma", cfg["gamma"])
        self.r = check_number("r", cfg["r"])
        self.q = check_number("q", cfg["q"])
        self.deltaI = check_number("deltaI", cfg["deltaI"])
        self.gammaI = check_number("gammaI", cfg["gammaI"])
        self.lambda_val = check_number("lambda_val", cfg["lambda_val"])
        self.deltaH = check_number("deltaH", cfg["deltaH"])
        self.alpha = check_number("alpha", cfg["alpha"])
        self.S0 = check_number("S0", cfg["S0"])
        self.E0 = check_number("E0", cfg["E0"])
        self.I0 = check_number("I0", cfg["I0"])
        self.Sq0 = check_number("Sq0", cfg["Sq0"])
        self.Eq0 = check_number("Eq0", cfg["Eq0"])
        self.H0 = check_number("H0", cfg["H0"])
        self.R0 = check_number("R0", cfg["R0"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.transitionCount = self.TRANSITION_COUNT
        check_compartments(self.N, {
            "S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0,
            "Sq0": self.Sq0, "Eq0": self.Eq0, "H0": self.H0,
        })
        self.time = None
        self.S = self.E = self.I = self.R = None
        self.Sq = self.Eq = self.H = None

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        S, E, I, R, Sq, Eq, H = y
        t_se = self.beta * self.r * S * I / self.N
        t_ei = self.sigma * E
        t_ir = self.gamma * I
        t_s_sq = self.q * S * I
        t_sq_s = self.lambda_val * Sq
        t_e_eq = self.alpha * E
        t_eq_h = self.deltaH * Eq
        t_i_h = self.deltaI * I
        t_h_r = self.gammaI * H
        dS = -t_se - t_s_sq + t_sq_s
        dE = t_se - t_ei - t_e_eq
        dI = t_ei - t_ir - t_i_h
        dR = t_ir + t_h_r
        dSq = t_s_sq - t_sq_s
        dEq = t_e_eq - t_eq_h
        dH = t_i_h + t_eq_h - t_h_r
        return np.array([dS, dE, dI, dR, dSq, dEq, dH])

    def solve_ode(self) -> None:
        """Integrate the system and store daily arrays as attributes."""
        y0 = [self.S0, self.E0, self.I0, self.R0, self.Sq0, self.Eq0, self.H0]
        traj = integrate_fixed_step(self._rhs, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.R = traj[:, 3].copy()
        self.Sq = traj[:, 4].copy()
        self.Eq = traj[:, 5].copy()
        self.H = traj[:, 6].copy()

    def to_dict(self) -> dict:
        """Return solved arrays as a dictionary (call solve_ode first)."""
        if self.time is None:
            raise RuntimeError("call solve_ode() before to_dict()")
        return {"time": self.time, "S": self.S, "E": self.E, "I": self.I,
                "R": self.R, "Sq": self.Sq, "Eq": self.Eq, "H": self.H}
