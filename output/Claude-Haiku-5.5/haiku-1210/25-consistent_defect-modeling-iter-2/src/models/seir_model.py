"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model.

Equations (per day, contact rate r):
    new = beta * r * S * (I + k * E * flag) / N     (k: latent factor, flag: latent infectiousness)
    dS/dt = -new
    dE/dt =  new - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

When ``latent_infectiousness`` is True, exposed (incubating) individuals also
transmit with weight ``latent_transmission_factor``.
"""

import logging

import numpy as np

from models.numerics import integrate_rk4
from models.validation import ParameterValidator, check_result_consistency

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_infectiousness": False,
    "latent_transmission_factor": 0.5,
}


class SEIRModel:
    """SEIR model with optional infectiousness during the latent period."""

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)
        if "S0" not in user:
            # Default S0 = N - E0 - I0 - R0 (PRD: S0 = N - 1 with E0=0, I0=1, R0=0)
            cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]

        ParameterValidator().check(
            cfg["N"],
            {"S0": cfg["S0"], "E0": cfg["E0"], "I0": cfg["I0"], "R0": cfg["R0"]},
            {
                "beta": cfg["beta"],
                "sigma": cfg["sigma"],
                "gamma": cfg["gamma"],
                "r": cfg["r"],
                "latent_transmission_factor": cfg["latent_transmission_factor"],
            },
            cfg["days"],
            cfg["dt"],
        )

        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.latent_infectiousness = bool(cfg["latent_infectiousness"])
        self.latent_transmission_factor = float(cfg["latent_transmission_factor"])
        self.R0_basic = self._compute_r0()

    def _compute_r0(self):
        """Basic reproduction number beta * r / gamma (infinite if gamma = 0)."""
        if self.gamma == 0.0:
            return float("inf") if self.beta * self.r > 0 else 0.0
        return self.beta * self.r / self.gamma

    def _derivatives(self, y):
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        pressure = i
        if self.latent_infectiousness:
            pressure = i + self.latent_transmission_factor * e
        new_infections = self.beta * self.r * s * pressure / self.N
        return np.array([
            -new_infections,
            new_infections - self.sigma * e,
            self.sigma * e - self.gamma * i,
            self.gamma * i,
        ])

    def run_simulation(self):
        """Run the simulation and return daily arrays and the basic R0."""
        traj = integrate_rk4(
            self._derivatives, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        result = {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.R0_basic),
        }
        for issue in check_result_consistency(result, self.N):
            logger.warning("SEIR consistency check: %s", issue)
        return result
