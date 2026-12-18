"""Susceptible-Exposed-Infectious-Recovered (SEIR) model with optional latent infectiousness."""

import numpy as np

from numerics import integrate_daily
from validation import ParameterValidator, build_config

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
    "includes_latent_infectiousness": False,
    "latent_factor": 0.5,
}


class SEIRModel:
    """SEIR model.

    Force of infection: beta*r*(I + w*E)/N, where w = latent_factor if the
    incubation-period infectiousness is enabled and 0 otherwise.
    """

    def __init__(self, config=None):
        cfg = build_config(DEFAULT_CONFIG, config, compartments=("E0", "I0", "R0"))
        ParameterValidator().validate(
            cfg,
            rate_keys=("beta", "sigma", "gamma"),
            contact_keys=("r",),
            positive_keys=("gamma",),
            initial_keys=("S0", "E0", "I0", "R0"),
        )
        self.name = "SEIR"
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.S0 = int(cfg["S0"])
        self.E0 = int(cfg["E0"])
        self.I0 = int(cfg["I0"])
        self.R0 = int(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.includes_latent_infectiousness = bool(cfg["includes_latent_infectiousness"])
        self.latent_factor = float(cfg["latent_factor"])
        if not 0.0 <= self.latent_factor <= 1.0:
            raise ValueError(f"latent_factor must lie in [0, 1], got {self.latent_factor}")
        self.simulation_days = self.days
        self.R0_basic = self.beta * self.r / self.gamma
        self._latent_weight = self.latent_factor if self.includes_latent_infectiousness else 0.0

    def _derivatives(self, y):
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        force = self.beta * self.r * (i + self._latent_weight * e) / self.N
        new_exposed = force * s
        return np.array(
            [
                -new_exposed,
                new_exposed - self.sigma * e,
                self.sigma * e - self.gamma * i,
                self.gamma * i,
            ]
        )

    def run_simulation(self):
        """Integrate the model; return daily arrays 'S', 'E', 'I', 'R', 'time' and 'R0_basic'."""
        traj = integrate_daily(
            self._derivatives, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1),
            "R0_basic": float(self.R0_basic),
        }
