"""SI (Susceptible-Infectious) model: dS/dt = -beta*r*S*I/N, dI/dt = +beta*r*S*I/N."""
from __future__ import annotations

import numpy as np

from models.common import merge_config, rk4_integrate
from models.validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": None,  # defaults to N - I0
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """Susceptible-Infectious model with contact rate r and transmission probability beta."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        if cfg["S0"] is None:
            cfg["S0"] = cfg["N"] - cfg["I0"] if isinstance(cfg["N"], (int, float)) else None
        ParameterValidator().ensure_valid(cfg, rates=("beta", "r"), initial=("S0", "I0"))
        self.config = cfg
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])

    def run_simulation(self) -> dict:
        """Integrate the SI model. Returns arrays S and I with one value per day (0..days)."""
        rate = self.beta * self.r / float(self.N)

        def deriv(_t, y):
            new_infections = rate * y[0] * y[1]
            return np.array([-new_infections, new_infections])

        out = rk4_integrate(deriv, [self.S0, self.I0], self.days, self.dt)
        return {"S": out[:, 0].copy(), "I": out[:, 1].copy()}
