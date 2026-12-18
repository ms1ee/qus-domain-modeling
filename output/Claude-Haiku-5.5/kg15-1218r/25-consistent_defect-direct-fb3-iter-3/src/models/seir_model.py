"""Deterministic SEIR (Susceptible-Exposed-Infectious-Recovered) model.

Force of infection: beta * r * S * (I + k * E) / N, where r is the contact
rate and k (``latent_infectiousness``) controls whether exposed individuals
are infectious during the incubation period (k = 0 means not infectious).
"""

import numpy as np

from models.utils import (default_susceptible, merge_config, raise_on_errors,
                          rk4_integrate, validate_initial_conditions,
                          validate_population, validate_rates,
                          validate_time_parameters)

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
    "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
    "latent_infectiousness": 0.0,
}
UPPER_BOUNDS = {"latent_infectiousness": 1.0}


class SEIRModel:
    """SEIR model with optional infectiousness during the latent period."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        explicit_s0 = config is not None and "S0" in config
        if not explicit_s0:
            cfg["S0"] = default_susceptible(cfg["N"], [cfg["E0"], cfg["I0"], cfg["R0"]])
        self.config = cfg
        for key, value in cfg.items():
            setattr(self, key, value)
        self._validate()

    def _validate(self):
        """Raise ValueError if any parameter is invalid."""
        errors = []
        errors += validate_population(self.N)
        errors += validate_rates(
            {"beta": self.beta, "sigma": self.sigma, "gamma": self.gamma,
             "r": self.r, "latent_infectiousness": self.latent_infectiousness},
            UPPER_BOUNDS,
        )
        errors += validate_initial_conditions(
            self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0}
        )
        errors += validate_time_parameters(self.days, self.dt)
        raise_on_errors(errors)

    @property
    def R0_basic(self):
        """Basic reproduction number beta * r / gamma (inf when gamma = 0)."""
        if float(self.gamma) == 0.0:
            return float("inf")
        return float(self.beta) * float(self.r) / float(self.gamma)

    def run_simulation(self):
        """Return S, E, I, R and time arrays plus the scalar "R0_basic"."""
        self._validate()
        contact = float(self.beta) * float(self.r)
        sigma, gamma = float(self.sigma), float(self.gamma)
        k_latent, N = float(self.latent_infectiousness), float(self.N)

        def deriv(y):
            S, E, I, _ = y
            infection = contact * S * (I + k_latent * E) / N
            return np.array([
                -infection,
                infection - sigma * E,
                sigma * E - gamma * I,
                gamma * I,
            ])

        y0 = [float(self.S0), float(self.E0), float(self.I0), float(self.R0)]
        traj = rk4_integrate(deriv, y0, int(self.days), float(self.dt))
        return {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": np.arange(traj.shape[0], dtype=float),
            "R0_basic": self.R0_basic,
        }
