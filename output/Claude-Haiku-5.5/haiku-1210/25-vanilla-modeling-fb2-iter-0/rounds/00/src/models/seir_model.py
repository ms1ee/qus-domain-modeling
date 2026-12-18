"""SEIR (Susceptible-Exposed-Infectious-Recovered) model.

    dS/dt = -beta * r * S * (I + k*E) / N
    dE/dt =  beta * r * S * (I + k*E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

k is the latent infectiousness (0 = exposed individuals are not infectious).
The basic reproduction number is R0 = beta * r * (k / sigma + 1 / gamma).
"""

import numpy as np

from .base import Model, default_susceptible, integrate_rk4, merge_config
from .validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectiousness": 0.0,
}


class SEIRModel(Model):
    """Deterministic SEIR model with optional infectiousness during incubation."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        if cfg["S0"] is None:
            cfg["S0"] = default_susceptible(cfg["N"], cfg["E0"], cfg["I0"], cfg["R0"])
        validator = ParameterValidator(cfg, "SEIR")
        validator.population("N")
        validator.time_parameters("days", "dt")
        validator.nonnegative(["beta", "sigma", "gamma", "r", "S0", "E0", "I0", "R0"])
        validator.rate_range(["latent_infectiousness"], upper=1.0)
        validator.nonzero_divisor("gamma", "R0 = beta*r/gamma is undefined and recovery never occurs")
        validator.nonzero_divisor("sigma", "the incubation period 1/sigma is undefined")
        validator.initial_sum(["S0", "E0", "I0", "R0"], "N")
        validator.raise_if_invalid()
        super().__init__("SEIR", cfg["days"], cfg["dt"])
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])
        self.latent_infectiousness = float(cfg["latent_infectiousness"])
        self.basic_reproduction_number = self.beta * self.r * (
            self.latent_infectiousness / self.sigma + 1.0 / self.gamma)

    def _rhs(self, y):
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        force = self.beta * self.r * s * (i + self.latent_infectiousness * e) / self.N
        return np.array([
            -force,
            force - self.sigma * e,
            self.sigma * e - self.gamma * i,
            self.gamma * i,
        ])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with "S", "E", "I", "R" and "time" arrays (one value per day)
            and "R0_basic", the basic reproduction number (float).
        """
        out = integrate_rk4(self._rhs, [self.S0, self.E0, self.I0, self.R0],
                            self.simulation_days, self.steps_per_day)
        return {
            "S": out[:, 0].copy(),
            "E": out[:, 1].copy(),
            "I": out[:, 2].copy(),
            "R": out[:, 3].copy(),
            "time": np.arange(self.simulation_days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
