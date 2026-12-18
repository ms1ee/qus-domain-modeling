"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model."""

from __future__ import annotations

import time

import numpy as np

from models.common import integrate_rk4, is_number
from models.validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectious": False,
}


class SEIRModel:
    """SEIR model with contact rate r.

    Force of infection: beta*r*S*(I + E*flag)/N, where flag = 1 if the
    incubation period is infectious (``latent_infectious``) and 0 otherwise.
    dS = -F, dE = F - sigma*E, dI = sigma*E - gamma*I, dR = gamma*I.
    """

    model_name = "SEIR"

    def __init__(self, config=None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        # When only N and the initial compartments are given, S0 follows the PRD rule S0 = N - E0 - I0 - R0.
        if config and "N" in config and "S0" not in config and all(
            is_number(cfg[k]) for k in ("N", "E0", "I0", "R0")
        ):
            cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
        validator = ParameterValidator()
        validator.validate_seir(cfg)
        validator.raise_if_invalid("SEIR model: ")
        self.config = cfg
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.S0 = int(cfg["S0"])
        self.E0 = int(cfg["E0"])
        self.I0 = int(cfg["I0"])
        self.initial_recovered = int(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.includes_latent_infectiousness = bool(cfg["latent_infectious"])
        self.runtime_seconds = 0.0

    @property
    def basic_reproduction_number(self) -> float:
        """Basic reproduction number; infinite when gamma = 0 (no division by zero)."""
        if self.gamma == 0.0:
            return float("inf")
        r0 = self.beta * self.r / self.gamma
        if self.includes_latent_infectiousness:
            if self.sigma == 0.0:
                return float("inf")
            r0 += self.beta * self.r / self.sigma
        return r0

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        s, e, i, _ = y
        infectious_pool = i + (e if self.includes_latent_infectiousness else 0.0)
        force = self.beta * self.r * s * infectious_pool / self.N
        return np.array([-force, force - self.sigma * e, self.sigma * e - self.gamma * i, self.gamma * i])

    def run_simulation(self) -> dict:
        """Run the simulation; returns S, E, I, R, time arrays and "R0_basic"."""
        start = time.perf_counter()
        y0 = [self.S0, self.E0, self.I0, self.initial_recovered]
        traj = integrate_rk4(self._derivatives, y0, self.days, self.dt)
        self.runtime_seconds = time.perf_counter() - start
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
