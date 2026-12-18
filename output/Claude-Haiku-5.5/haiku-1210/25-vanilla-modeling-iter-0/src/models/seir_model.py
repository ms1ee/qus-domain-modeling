"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (contact rate r, transmission rate beta):
    force = beta * r * S * I / N        (or (I + E) when infectious_during_latency)
    dS/dt = -force
    dE/dt =  force - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta * r / gamma.
"""

from __future__ import annotations

import numpy as np

from validation import ensure_valid, validate_model_inputs
from .common import basic_reproduction_number, integrate_rk4, merge_config

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,     # None -> N - E0 - I0 - R0 (i.e. N-1 with the PRD defaults)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "infectious_during_latency": False,
}


class SEIRModel:
    """SEIR epidemic model with optional infectiousness during latency."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: Optional mapping overriding ``DEFAULT_CONFIG``.
                ``infectious_during_latency`` switches on transmission from
                exposed individuals.

        Raises:
            ValueError: If parameters are invalid.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.sigma = cfg["sigma"]
        self.gamma = cfg["gamma"]
        self.r = cfg["r"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.R0_initial = cfg["R0"]
        self.S0 = cfg["S0"] if cfg["S0"] is not None else (
            self.N - self.E0 - self.I0 - self.R0_initial)
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.infectious_during_latency = bool(cfg["infectious_during_latency"])
        ensure_valid(validate_model_inputs(
            "SEIR", self.N,
            {"beta": self.beta, "sigma": self.sigma, "gamma": self.gamma, "r": self.r},
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0_initial},
            self.days, self.dt,
        ))
        self.R0_basic = basic_reproduction_number(self.beta * self.r, self.gamma)

    def _deriv(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        load = i + e if self.infectious_during_latency else i
        force = self.beta * self.r * s * load / self.N
        incubation = self.sigma * e
        recovery = self.gamma * i
        return np.array([-force, force - incubation, incubation - recovery, recovery])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns:
            Dictionary with arrays ``"S"``, ``"E"``, ``"I"``, ``"R"``,
            ``"time"`` and the scalar ``"R0_basic"``.
        """
        y0 = [self.S0, self.E0, self.I0, self.R0_initial]
        data = integrate_rk4(self._deriv, y0, self.days, self.dt)
        return {
            "time": np.arange(int(self.days) + 1, dtype=float),
            "S": data[:, 0],
            "E": data[:, 1],
            "I": data[:, 2],
            "R": data[:, 3],
            "R0_basic": self.R0_basic,
        }
