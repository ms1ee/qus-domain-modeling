"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (r is the contact rate, epsilon the infectiousness of exposed people):
    dS/dt = -k * S * (I + epsilon * E)     with k = beta * r / N
    dE/dt =  k * S * (I + epsilon * E) - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``latent_infectiousness`` (epsilon) defaults to 0, meaning exposed people are
not infectious. It is used by the latent-period comparison study.
"""

import math

import numpy as np

from models.base import EpidemicModel, build_config, integrate_daily, raise_on_invalid
from parameter_validator import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectiousness": 0.0,
}


class SEIRModel(EpidemicModel):
    """SEIR model with the PRD defaults (N=10000, S0=N-1, E0=0, I0=1, R0=0)."""

    def __init__(self, config=None):
        """Create the model. Config keys: N, beta, sigma, gamma, r, S0, E0, I0, R0,
        days, dt, latent_infectiousness. S0 defaults to N - E0 - I0 - R0.
        """
        cfg = build_config(DEFAULT_CONFIG, config, ("S0", ["E0", "I0", "R0"]))
        validator = ParameterValidator()
        validator.validate_seir(cfg)
        raise_on_invalid(validator)

        super().__init__("SEIR", cfg["days"], cfg["dt"])
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.latent_infectiousness = float(cfg["latent_infectiousness"])
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.result = None

    def basic_reproduction_number(self):
        """Return R0 = beta * r / gamma (inf when gamma == 0)."""
        product = self.beta * self.r
        if self.gamma == 0:
            return math.inf if product > 0 else 0.0
        return product / self.gamma

    def _rhs(self):
        """Return the right-hand side function of the SEIR equations."""
        coefficient = self.beta * self.r / float(self.N)
        epsilon = self.latent_infectiousness
        sigma = self.sigma
        gamma = self.gamma

        def rhs(_t, y):
            s_val, e_val, i_val, _r_val = y
            force = coefficient * s_val * (i_val + epsilon * e_val)
            return [
                -force,
                force - sigma * e_val,
                sigma * e_val - gamma * i_val,
                gamma * i_val,
            ]

        return rhs

    def run_simulation(self):
        """Integrate the model.

        Returns
        -------
        dict
            ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"time"``: daily numpy arrays;
            ``"R0_basic"``: float basic reproduction number.
        """
        trajectory = integrate_daily(
            self._rhs(),
            [self.S0, self.E0, self.I0, self.R0],
            self.simulation_days,
            self.time_step_days,
        )
        self.result = {
            "time": np.arange(self.simulation_days + 1, dtype=float),
            "S": trajectory[:, 0],
            "E": trajectory[:, 1],
            "I": trajectory[:, 2],
            "R": trajectory[:, 3],
            "R0_basic": float(self.basic_reproduction_number()),
        }
        return self.result
