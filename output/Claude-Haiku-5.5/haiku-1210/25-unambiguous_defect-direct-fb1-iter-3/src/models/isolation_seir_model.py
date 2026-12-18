"""Seven-compartment SEIR model with isolation and hospital treatment (PRD 2.3).

Compartments: S, E, I, Sq (susceptible in isolation), Eq (exposed in
isolation), H (hospitalised), R (removed/recovered).

Transitions:
    S  -> E   beta * S * I / N         (contact infection)
    S  -> Sq  q * S                    (isolation of susceptibles)
    Sq -> S   lambda_val * Sq          (release from isolation)
    E  -> I   sigma * E                (incubation ends)
    E  -> Eq  alpha * E                (exposed isolation)
    Eq -> R   deltaH * Eq              (isolated exposed cleared)
    I  -> H   deltaI * I               (hospitalisation)
    I  -> R   gamma * I                (recovery)
    H  -> R   gammaI * H               (recovery of hospitalised cases)

A rate of 0 disables the corresponding transition.
"""

import numpy as np
from scipy.integrate import solve_ivp

from config import DEFAULT_CONFIG
from models._common import (
    check_days,
    check_dt,
    check_nonnegative,
    check_population,
    check_positive,
    merge_config,
)


class IsolationSEIRModel:
    """SEIR model extended with isolation and hospital states.

    Call ``solve_ode()`` to compute the trajectories. The result arrays are
    stored as attributes ``time, S, E, I, Sq, Eq, H, R``.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG["isolation_seir"], config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.q = check_nonnegative("q", cfg["q"])
        self.deltaI = check_nonnegative("deltaI", cfg["deltaI"])
        self.gammaI = check_nonnegative("gammaI", cfg["gammaI"])
        self.lambda_val = check_nonnegative("lambda_val", cfg["lambda_val"])
        self.deltaH = check_nonnegative("deltaH", cfg["deltaH"])
        self.alpha = check_nonnegative("alpha", cfg["alpha"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.Sq0 = check_nonnegative("Sq0", cfg["Sq0"])
        self.Eq0 = check_nonnegative("Eq0", cfg["Eq0"])
        self.H0 = check_nonnegative("H0", cfg["H0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        self.S0 = check_nonnegative(
            "S0", cfg.get("S0", self.N - self.E0 - self.I0 - self.Sq0
                          - self.Eq0 - self.H0 - self.R0))
        check_population(self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0,
                                  "Sq0": self.Sq0, "Eq0": self.Eq0,
                                  "H0": self.H0, "R0": self.R0})
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

        self.time = None
        self.S = self.E = self.I = None
        self.Sq = self.Eq = self.H = self.R = None

    def _rhs(self, _t, y):
        """Right-hand side of the seven-compartment system."""
        s, e, i, sq, eq, h, _r = y
        infection = self.beta * s * i / self.N
        to_sq = self.q * s
        from_sq = self.lambda_val * sq
        progression = self.sigma * e
        to_eq = self.alpha * e
        eq_out = self.deltaH * eq
        hospitalised = self.deltaI * i
        recover_i = self.gamma * i
        recover_h = self.gammaI * h
        return np.array([
            -infection - to_sq + from_sq,
            infection - progression - to_eq,
            progression - hospitalised - recover_i,
            to_sq - from_sq,
            to_eq - eq_out,
            hospitalised - recover_h,
            recover_i + recover_h + eq_out,
        ])

    def solve_ode(self):
        """Solve the ODE system and store the daily trajectories as attributes."""
        y0 = np.array([self.S0, self.E0, self.I0, self.Sq0,
                       self.Eq0, self.H0, self.R0], dtype=float)
        t_eval = np.arange(self.days + 1, dtype=float)
        sol = solve_ivp(self._rhs, (0.0, float(self.days)), y0,
                        t_eval=t_eval, method="LSODA",
                        max_step=self.dt, rtol=1e-8, atol=1e-10)
        if not sol.success or sol.y.shape[1] != self.days + 1:
            raise RuntimeError(f"ODE solver failed: {sol.message}")
        values = np.maximum(sol.y, 0.0)
        self.time = t_eval
        (self.S, self.E, self.I, self.Sq,
         self.Eq, self.H, self.R) = values
