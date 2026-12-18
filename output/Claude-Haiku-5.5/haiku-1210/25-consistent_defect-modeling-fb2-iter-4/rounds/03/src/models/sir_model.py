"""SIR (Susceptible-Infectious-Recovered) model with parameter validation."""
from __future__ import annotations

import math

import numpy as np

from models.common import merge_config, rk4_integrate
from models.validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,  # defaults to N - I0 - R0
    "I0": 1,
    "R0": 0,  # initial number of recovered individuals
    "days": 100,
    "dt": 0.1,
}


def basic_reproduction_number(beta: float, gamma: float) -> float:
    """R0 = beta / gamma. Division-safe helper: infinite if gamma = 0 (beta > 0)."""
    if gamma == 0:
        return math.inf if beta > 0 else math.nan
    return beta / gamma


class SIRModel:
    """SIR model. Parameter errors are raised as ValueError in the constructor."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        if cfg["S0"] is None and isinstance(cfg["N"], (int, float)):
            cfg["S0"] = cfg["N"] - cfg["I0"] - cfg["R0"] if isinstance(cfg["I0"], (int, float)) \
                and isinstance(cfg["R0"], (int, float)) else None
        validator = ParameterValidator().ensure_valid(
            cfg,
            rates=("beta", "gamma"),
            initial=("S0", "I0", "R0"),
        )
        # gamma = 0 makes R0 = beta/gamma undefined (division by zero); reject it clearly.
        if float(cfg["gamma"]) == 0:
            raise ValueError(
                "Invalid model parameters: gamma=0 is not allowed for SIRModel because the "
                "basic reproduction number R0 = beta/gamma is undefined (division by zero); "
                "use SIModel for the no-recovery case"
            )
        self.warnings = list(validator.warnings)
        self.config = cfg
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.basic_reproduction_number = basic_reproduction_number(self.beta, self.gamma)

    def run_simulation(self) -> dict:
        """Integrate the SIR model. Returns arrays S, I, R with one value per day (0..days)."""
        beta, gamma, n = self.beta, self.gamma, float(self.N)

        def deriv(_t, y):
            s, i, _r = y[0], y[1], y[2]
            new_infections = beta * s * i / n
            return np.array([-new_infections, new_infections - gamma * i, gamma * i])

        out = rk4_integrate(deriv, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {"S": out[:, 0].copy(), "I": out[:, 1].copy(), "R": out[:, 2].copy()}
