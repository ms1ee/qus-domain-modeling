"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model."""
from __future__ import annotations

import numpy as np

from .common import (check_compartments, check_days, check_dt, check_number,
                     merge_config)

# Standard SEIR with frequency-dependent incidence, integrated with explicit
# Euler steps (one step per dt; daily steps when dt = 1):
#   dS/dt = -beta*S*I/N
#   dE/dt = beta*S*(I + eps*E)/N - sigma*E
#   dI/dt = sigma*E - gamma*I
#   dR/dt = gamma*I
# Basic reproduction number: R0 = beta/gamma.
DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1,
    "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model.

    Attributes:
        N: total population.
        R0: initial number of recovered individuals (config key ``R0``).
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_number("N", cfg["N"], minimum=0.0, strict=True)
        self.beta = check_number("beta", cfg["beta"])
        self.sigma = check_number("sigma", cfg["sigma"], minimum=0.0, strict=True)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0.0, strict=True)
        self.E0 = check_number("E0", cfg["E0"])
        self.I0 = check_number("I0", cfg["I0"])
        self.R0 = check_number("R0", cfg["R0"])
        self.latent_infectiousness = check_number(
            "latent_infectiousness", cfg["latent_infectiousness"])
        if cfg["S0"] is None:
            cfg["S0"] = self.N - self.E0 - self.I0 - self.R0
        self.S0 = check_number("S0", cfg["S0"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        check_compartments(self.N, {"S0": self.S0, "E0": self.E0,
                                    "I0": self.I0, "R0": self.R0})

    def basic_reproduction_number(self) -> float:
        """Return R0 = beta / gamma."""
        return self.beta / self.gamma

    def _rhs(self, y) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        S, E, I, _ = y
        infection = self.beta * S * (I + self.latent_infectiousness * E) / self.N
        progression = self.sigma * E
        recovery = self.gamma * I
        return np.array([-infection, infection - progression,
                         progression - recovery, recovery])

    def run_simulation(self) -> dict:
        """Run the simulation and return S, E, I, R, time and R0_basic."""
        steps = int(round(1.0 / self.dt))
        h = self.dt
        y = np.array([self.S0, self.E0, self.I0, self.R0], dtype=float)
        out = np.empty((self.days + 1, 4))
        out[0] = y
        for day in range(1, self.days + 1):
            for _ in range(steps):
                y = y + h * self._rhs(y)
                y = np.maximum(y, 0.0)
            if not np.all(np.isfinite(y)):
                raise RuntimeError("numerical integration became unstable; reduce dt")
            out[day] = y
        return {
            "time": np.arange(self.days + 1),
            "S": out[:, 0].copy(),
            "E": out[:, 1].copy(),
            "I": out[:, 2].copy(),
            "R": out[:, 3].copy(),
            "R0_basic": float(self.basic_reproduction_number()),
        }
