"""Improved SEIR model with susceptible isolation, exposed isolation and hospital treatment.

Seven compartments: S, E, I, Sq (susceptible in isolation), Eq (exposed in isolation),
H (hospitalised) and R. Flows:
    S  -> E   : beta*S*I/N          (infection)
    S  -> Sq  : q*S                 (susceptible isolation)
    Sq -> S   : lambda_val*Sq       (release from isolation)
    E  -> I   : sigma*E             (symptom onset)
    E  -> Eq  : alpha*E             (exposed isolation)
    Eq -> H   : deltaH*Eq           (hospital transfer of isolated exposed)
    I  -> H   : deltaI*I            (hospitalisation)
    I  -> R   : gamma*I             (recovery)
    H  -> R   : gammaI*H            (recovery in hospital)
"""

import numpy as np
from scipy.integrate import solve_ivp

from validation import (
    require_int_at_least,
    require_nonnegative,
    require_positive,
    require_sum,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.5,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.02,
    "alpha": 0.05,
    "S0": 9990,
    "E0": 0,
    "I0": 10,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}

STATE_NAMES = ("S", "E", "I", "Sq", "Eq", "H", "R")


class IsolationSEIRModel:
    """Seven-state SEIR model with isolation and hospital treatment."""

    def __init__(self, config=None):
        user = dict(config or {})
        merged = dict(DEFAULT_CONFIG)
        merged.update(user)
        if "S0" not in user:
            # Derive the susceptible count from N when it is not given explicitly.
            merged["S0"] = (merged["N"] - merged["E0"] - merged["I0"]
                            - merged["Sq0"] - merged["Eq0"] - merged["H0"] - merged["R0"])
        self.config = merged
        self._validate()
        self.N = float(merged["N"])
        self.beta = float(merged["beta"])
        self.sigma = float(merged["sigma"])
        self.gamma = float(merged["gamma"])
        self.q = float(merged["q"])
        self.deltaI = float(merged["deltaI"])
        self.gammaI = float(merged["gammaI"])
        self.lambda_val = float(merged["lambda_val"])
        self.deltaH = float(merged["deltaH"])
        self.alpha = float(merged["alpha"])
        self.days = int(merged["days"])
        self.dt = float(merged["dt"])
        self.initial_state = np.array(
            [float(merged[key]) for key in ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")],
            dtype=float,
        )
        self.S = self.E = self.I = self.Sq = self.Eq = self.H = self.R = None
        self.time = None

    def _validate(self):
        """Check parameter validity and raise ValueError on invalid input."""
        c = self.config
        require_positive("N", c["N"])
        for key in ("beta", "sigma", "gamma", "q", "deltaI", "gammaI",
                    "lambda_val", "deltaH", "alpha"):
            require_nonnegative(key, c[key])
        require_positive("sigma", c["sigma"])
        require_positive("gamma", c["gamma"])
        parts = {key: c[key] for key in ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")}
        for key, value in parts.items():
            require_nonnegative(key, value)
        require_sum("initial states", parts, c["N"])
        require_int_at_least("days", c["days"], 1)
        require_positive("dt", c["dt"])

    def _rhs(self, _t, y):
        """Right-hand side of the seven-state ODE system."""
        S, E, I, Sq, Eq, H, R = y
        infection = self.beta * S * I / self.N
        dS = -infection - self.q * S + self.lambda_val * Sq
        dE = infection - (self.sigma + self.alpha) * E
        dI = self.sigma * E - (self.deltaI + self.gamma) * I
        dSq = self.q * S - self.lambda_val * Sq
        dEq = self.alpha * E - self.deltaH * Eq
        dH = self.deltaI * I + self.deltaH * Eq - self.gammaI * H
        dR = self.gamma * I + self.gammaI * H
        return [dS, dE, dI, dSq, dEq, dH, dR]

    def solve_ode(self):
        """Integrate the ODE system and store daily values as attributes."""
        t_eval = np.arange(self.days + 1, dtype=float)
        sol = solve_ivp(
            self._rhs,
            (0.0, float(self.days)),
            self.initial_state,
            t_eval=t_eval,
            method="LSODA",
            rtol=1e-8,
            atol=1e-10,
        )
        if not sol.success or sol.y.shape[1] != len(t_eval):
            raise RuntimeError(f"ODE integration failed: {sol.message}")
        values = np.clip(sol.y, 0.0, None)
        self.time = t_eval
        self.S, self.E, self.I, self.Sq, self.Eq, self.H, self.R = values
