"""Susceptible-Infectious (SI) model for a closed population."""

from __future__ import annotations

import numpy as np

from models.base import conservation_error, derive_susceptible, integrate_rk4
from models.validation import ParameterValidator, raise_if_invalid


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N.

    Config keys: N, beta, r, S0, I0, days, dt.
    """

    DEFAULTS = {
        "N": 10000,
        "beta": 0.01,
        "r": 10.0,
        "S0": 9999,
        "I0": 1,
        "days": 200,
        "dt": 1.0,
    }

    def __init__(self, config=None):
        cfg = dict(self.DEFAULTS)
        cfg.update(config or {})
        if cfg.get("S0") is None:
            cfg["S0"] = derive_susceptible(cfg, ["I0"])
        raise_if_invalid(ParameterValidator().validate("si", cfg))
        self.config = cfg
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = int(cfg["S0"])
        self.I0 = int(cfg["I0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.last_conservation_error = 0.0

    @property
    def effective_rate(self) -> float:
        """Effective contact rate beta*r."""
        return self.beta * self.r

    def _rhs(self, y):
        susceptible, infected = y
        new_cases = self.beta * self.r * susceptible * infected / self.N
        return np.array([-new_cases, new_cases])

    def run_simulation(self) -> dict:
        """Integrate the SI model; returns arrays S and I, one value per day 0..days."""
        traj = integrate_rk4(self._rhs, [self.S0, self.I0], self.days, self.dt)
        self.last_conservation_error = conservation_error(traj, self.N)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
