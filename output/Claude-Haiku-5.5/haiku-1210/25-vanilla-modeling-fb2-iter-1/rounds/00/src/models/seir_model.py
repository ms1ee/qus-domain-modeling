"""Deterministic SEIR (Susceptible-Exposed-Infectious-Recovered) model."""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.integrator import rk4_integrate
from models.validation import raise_if_invalid, validate_config
from project_config import DEFAULT_SEIR_CONFIG


class SEIRModel:
    """SEIR model with bilinear incidence.

    Force of infection: lambda = beta * r * (I + [E if infectious_in_latent_period]) / N.
    Equations:
        dS/dt = -lambda * S
        dE/dt = lambda * S - sigma * E
        dI/dt = sigma * E - gamma * I
        dR/dt = gamma * I
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        if config is not None and not isinstance(config, dict):
            raise ValueError("config must be a dictionary or None")
        cfg = {**DEFAULT_SEIR_CONFIG, **(config or {})}
        raise_if_invalid(
            validate_config(
                cfg,
                nonnegative=("beta", "sigma", "r"),
                positive=("gamma",),
                compartments=("S0", "E0", "I0", "R0"),
                zero_hints={"gamma": "gamma=0 makes R0=beta*r/gamma undefined"},
            )
        )
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.initial_susceptible = float(cfg["S0"])
        self.initial_exposed = float(cfg["E0"])
        self.initial_infectious = float(cfg["I0"])
        self.initial_recovered = float(cfg["R0"])
        self.simulation_days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.infectious_in_latent_period = bool(cfg["infectious_in_latent_period"])
        self.R0_basic = self.beta * self.r / self.gamma

    def run_simulation(self) -> Dict[str, Any]:
        """Integrate the SEIR model.

        Returns a dict with arrays S, E, I, R, time and the float "R0_basic".
        """
        population = float(self.N)
        contact_rate = self.beta * self.r
        latent_infectious = self.infectious_in_latent_period

        def rhs(_t: float, y: np.ndarray) -> np.ndarray:
            s, e, i, _r = y
            source = i + (e if latent_infectious else 0.0)
            infection = contact_rate * source * s / population
            return np.array([
                -infection,
                infection - self.sigma * e,
                self.sigma * e - self.gamma * i,
                self.gamma * i,
            ])

        traj = rk4_integrate(
            rhs,
            [self.initial_susceptible, self.initial_exposed,
             self.initial_infectious, self.initial_recovered],
            self.simulation_days,
            self.dt,
        )
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.simulation_days + 1, dtype=float),
            "R0_basic": float(self.R0_basic),
        }
