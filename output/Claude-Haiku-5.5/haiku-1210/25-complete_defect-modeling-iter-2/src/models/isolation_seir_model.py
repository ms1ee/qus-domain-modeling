"""Seven-state SEIR model with isolation (Sq, Eq) and hospital treatment (H) compartments.

States: S, E, I, Sq (isolated susceptible), Eq (isolated exposed), H (hospitalised), R.

Transitions (rate constant in brackets):
    S  -> E    infection            beta * S * I / N
    E  -> I    progression          sigma * E
    I  -> R    recovery             gamma * I
    S  -> Sq   isolation of susceptibles            q * S
    Sq -> S    release of isolated susceptibles     lambda_val * Sq
    E  -> Eq   isolation of exposed individuals     alpha * E
    I  -> H    hospitalisation                      deltaI * I
    H  -> R    recovery of hospitalised individuals gammaI * H
    Eq -> R    release of isolated exposed          deltaH * Eq

A rate of 0 disables the corresponding transition. Infection of isolated individuals
is impossible, and isolated exposed individuals do not transmit.
"""

from __future__ import annotations

import numpy as np

from config import ISOLATION_SEIR_DEFAULTS, merge_config
from models.integrator import integrate_rk4
from validation import (check_days, check_non_negative, check_positive,
                        check_time_step, resolve_susceptible)

RATE_KEYS = ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
             "lambda_val", "deltaH", "alpha")
STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """Isolation-enhanced SEIR model integrated with fixed-step RK4."""

    def __init__(self, config=None):
        cfg = merge_config(ISOLATION_SEIR_DEFAULTS, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        for key in RATE_KEYS:
            setattr(self, key, check_non_negative(key, cfg[key]))
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.Sq0 = check_non_negative("Sq0", cfg["Sq0"])
        self.Eq0 = check_non_negative("Eq0", cfg["Eq0"])
        self.H0 = check_non_negative("H0", cfg["H0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        self.S0 = resolve_susceptible(
            self.N, cfg["S0"],
            {"E0": self.E0, "I0": self.I0, "Sq0": self.Sq0,
             "Eq0": self.Eq0, "H0": self.H0, "R0": self.R0})
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        self.time: np.ndarray | None = None
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None

    def _initial_state(self) -> list[float]:
        return [self.S0, self.E0, self.I0, self.Sq0, self.Eq0, self.H0, self.R0]

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the seven-state system."""
        s, e, i, sq, eq, h, r = y
        s_to_e = self.beta * s * i / self.N
        e_to_i = self.sigma * e
        i_to_r = self.gamma * i
        s_to_sq = self.q * s
        sq_to_s = self.lambda_val * sq
        e_to_eq = self.alpha * e
        i_to_h = self.deltaI * i
        h_to_r = self.gammaI * h
        eq_to_r = self.deltaH * eq

        d_s = -s_to_e - s_to_sq + sq_to_s
        d_e = s_to_e - e_to_i - e_to_eq
        d_i = e_to_i - i_to_r - i_to_h
        d_sq = s_to_sq - sq_to_s
        d_eq = e_to_eq - eq_to_r
        d_h = i_to_h - h_to_r
        d_r = i_to_r + h_to_r + eq_to_r
        return np.array([d_s, d_e, d_i, d_sq, d_eq, d_h, d_r])

    def solve_ode(self) -> None:
        """Integrate the system and store the trajectories as attributes.

        Sets ``time``, ``S``, ``E``, ``I``, ``Sq``, ``Eq``, ``H``, ``R`` (one value per
        day from day 0 to ``days``).
        """
        traj = integrate_rk4(self._derivatives, self._initial_state(), self.days, self.dt)
        self.time = np.arange(self.days + 1, dtype=float)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.Sq = traj[:, 3].copy()
        self.Eq = traj[:, 4].copy()
        self.H = traj[:, 5].copy()
        self.R = traj[:, 6].copy()

    def run_simulation(self) -> dict:
        """Convenience wrapper: solve and return all trajectories in a dictionary."""
        self.solve_ode()
        return {"time": self.time, "S": self.S, "E": self.E, "I": self.I,
                "Sq": self.Sq, "Eq": self.Eq, "H": self.H, "R": self.R}
