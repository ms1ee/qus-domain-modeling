"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model."""

import numpy as np

from models.base_model import Model
from models.numerics import check_number, check_time_settings, rk4_integrate

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,       # incubation-to-infection rate (E -> I)
    "gamma": 0.1,       # recovery rate (I -> R)
    "r": 20,            # contact rate
    "S0": None,         # None means N - E0 - I0 - R0
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,        # "several months"
    "dt": 0.1,
    "infectious_during_latent": False,
    "latent_infectiousness": 0.5,
}


class SEIRModel(Model):
    """SEIR model with an optional infectiousness of exposed individuals.

    Force of infection: lambda = beta * r * (I + k * E) * S / N, where
    k = latent_infectiousness if infectious_during_latent else 0.

    dS/dt = -lambda
    dE/dt =  lambda - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

    Basic reproduction number:
        R0 = beta * r * (1/gamma + k/sigma)
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.sigma = check_number("sigma", cfg["sigma"], minimum=0, strict=True)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0, strict=True)
        self.r = check_number("r (contact rate)", cfg["r"], minimum=0)
        self.E0 = check_number("E0", cfg["E0"], minimum=0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        self.R0 = check_number("R0 (initial recovered)", cfg["R0"], minimum=0)
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = check_number("S0", cfg["S0"], minimum=0)
        total = self.S0 + self.E0 + self.I0 + self.R0
        if total > self.N * (1.0 + 1e-9):
            raise ValueError(f"initial compartments sum to {total}, which exceeds N ({self.N})")
        self.infectious_during_latent = bool(cfg["infectious_during_latent"])
        self.latent_infectiousness = check_number(
            "latent_infectiousness", cfg["latent_infectiousness"], minimum=0)
        self.latent_factor = self.latent_infectiousness if self.infectious_during_latent else 0.0
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        self.R0_basic = self.beta * self.r * (1.0 / self.gamma + self.latent_factor / self.sigma)
        super().__init__("SEIR", self.N, self.days)

    def _derivative(self, y):
        """Right-hand side of the SEIR equations."""
        s, e, i, rec = y
        force = self.beta * self.r * (i + self.latent_factor * e) * s / self.N
        return np.array([
            -force,
            force - self.sigma * e,
            self.sigma * e - self.gamma * i,
            self.gamma * i,
        ])

    def run_simulation(self):
        """Integrate the model.

        Returns a dict with arrays "S", "E", "I", "R", "time" (day index, one value per
        day) and "R0_basic" (float).
        """
        traj = rk4_integrate(self._derivative, [self.S0, self.E0, self.I0, self.R0],
                             self.days, self.dt)
        return {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.R0_basic),
        }
