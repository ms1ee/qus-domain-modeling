"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model."""
from __future__ import annotations

import numpy as np

from .common import (check_compartments, check_days, check_dt, check_number,
                     integrate_fixed_step, merge_config)

# Parameters follow the PRD. Force of infection: beta * r * S * (I + eps*E) / N,
# so the basic reproduction number is beta * r / gamma.
DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 10.0,
    "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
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
        self.r = check_number("r", cfg["r"])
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
        """Return R0 = beta * r / gamma."""
        return self.beta * self.r / self.gamma

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        S, E, I, _ = y
        infection = (self.beta * self.r * S
                     * (I + self.latent_infectiousness * E) / self.N)
        progression = self.sigma * E
        recovery = self.gamma * I
        return np.array([-infection, infection - progression,
                         progression - recovery, recovery])

    def run_simulation(self) -> dict:
        """Run the simulation and return S, E, I, R, time and R0_basic."""
        traj = integrate_fixed_step(self._rhs, [self.S0, self.E0, self.I0, self.R0],
                                    self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "R0_basic": float(self.basic_reproduction_number()),
        }
