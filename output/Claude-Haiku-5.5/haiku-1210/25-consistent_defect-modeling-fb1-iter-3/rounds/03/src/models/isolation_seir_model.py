"""Improved SEIR model with isolation compartments (seven states)."""

from __future__ import annotations

from typing import Optional

import numpy as np

from models.base import (
    check_days,
    check_dt,
    check_nonnegative,
    check_positive,
    integrate_rk4,
)

STATE_NAMES = ("S", "E", "I", "R", "Sq", "Eq", "H")


class IsolationSEIRModel:
    """SEIR model with susceptible isolation (Sq), exposed isolation (Eq) and hospitalization (H).

    Transitions (seven compartments):
      S  -> E    beta*S*I/N         infection
      S  -> Sq   q*S                susceptible isolation
      Sq -> S    lambda_val*Sq      release from susceptible isolation
      E  -> I    sigma*E            onset of infectiousness
      E  -> Eq   alpha*E            exposed isolation
      Eq -> I    deltaH*Eq          isolated exposed become infectious
      I  -> H    deltaI*I           hospitalization
      I  -> R    gamma*I            recovery
      H  -> R    gammaI*H           recovery of hospitalized cases

    A rate of zero disables the corresponding transition.
    """

    def __init__(self, config: Optional[dict]) -> None:
        if config is None:
            raise ValueError("IsolationSEIRModel requires a configuration dictionary")
        if not isinstance(config, dict):
            raise ValueError("config must be a dict")
        self._require_keys(config)
        self.N = check_positive("N", config["N"])
        self.beta = check_nonnegative("beta", config["beta"])
        self.sigma = check_nonnegative("sigma", config["sigma"])
        self.gamma = check_nonnegative("gamma", config["gamma"])
        self.q = check_nonnegative("q", config["q"])
        self.deltaI = check_nonnegative("deltaI", config["deltaI"])
        self.gammaI = check_nonnegative("gammaI", config["gammaI"])
        self.lambda_val = check_nonnegative("lambda_val", config["lambda_val"])
        self.deltaH = check_nonnegative("deltaH", config["deltaH"])
        self.alpha = check_nonnegative("alpha", config["alpha"])
        self.S0 = check_nonnegative("S0", config["S0"])
        self.E0 = check_nonnegative("E0", config["E0"])
        self.I0 = check_nonnegative("I0", config["I0"])
        self.Sq0 = check_nonnegative("Sq0", config["Sq0"])
        self.Eq0 = check_nonnegative("Eq0", config["Eq0"])
        self.H0 = check_nonnegative("H0", config["H0"])
        self.R0 = check_nonnegative("R0", config["R0"])
        self.days = check_days(config["days"])
        self.dt = check_dt(config["dt"])
        total = (
            self.S0 + self.E0 + self.I0 + self.R0 + self.Sq0 + self.Eq0 + self.H0
        )
        if abs(total - self.N) > 1e-6 * max(1.0, self.N):
            raise ValueError(
                f"initial conditions sum to {total}, which must equal N={self.N}"
            )
        # Filled by solve_ode().
        self.time: np.ndarray = np.zeros(0)
        self.S: np.ndarray = np.zeros(0)
        self.E: np.ndarray = np.zeros(0)
        self.I: np.ndarray = np.zeros(0)
        self.R: np.ndarray = np.zeros(0)
        self.Sq: np.ndarray = np.zeros(0)
        self.Eq: np.ndarray = np.zeros(0)
        self.H: np.ndarray = np.zeros(0)

    @staticmethod
    def _require_keys(config: dict) -> None:
        required = (
            "N", "beta", "sigma", "gamma", "q", "deltaI", "gammaI", "lambda_val",
            "deltaH", "alpha", "S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0", "days", "dt",
        )
        missing = [key for key in required if key not in config]
        if missing:
            raise ValueError(f"missing configuration keys: {', '.join(missing)}")

    def _derivatives(self, state: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-compartment ODE system."""
        s_val, e_val, i_val, _, sq_val, eq_val, h_val = state
        infection = self.beta * s_val * i_val / self.N
        isolate_s = self.q * s_val
        release_s = self.lambda_val * sq_val
        progress = self.sigma * e_val
        isolate_e = self.alpha * e_val
        symptomatic = self.deltaH * eq_val
        hospitalize = self.deltaI * i_val
        recover_i = self.gamma * i_val
        recover_h = self.gammaI * h_val
        d_s = -infection - isolate_s + release_s
        d_e = infection - progress - isolate_e
        d_i = progress + symptomatic - hospitalize - recover_i
        d_r = recover_i + recover_h
        d_sq = isolate_s - release_s
        d_eq = isolate_e - symptomatic
        d_h = hospitalize - recover_h
        return np.array([d_s, d_e, d_i, d_r, d_sq, d_eq, d_h])

    def solve_ode(self) -> None:
        """Integrate the model and store one value per day in the state attributes."""
        y0 = [self.S0, self.E0, self.I0, self.R0, self.Sq0, self.Eq0, self.H0]
        trajectory = integrate_rk4(self._derivatives, y0, self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = trajectory[:, 0].copy()
        self.E = trajectory[:, 1].copy()
        self.I = trajectory[:, 2].copy()
        self.R = trajectory[:, 3].copy()
        self.Sq = trajectory[:, 4].copy()
        self.Eq = trajectory[:, 5].copy()
        self.H = trajectory[:, 6].copy()
