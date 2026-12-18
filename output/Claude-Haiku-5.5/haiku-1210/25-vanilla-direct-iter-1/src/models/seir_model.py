"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model."""

import numpy as np

from .common import (
    integrate_rk4,
    require_in_range,
    require_non_negative,
    require_number,
    require_positive,
    validate_initial_conditions,
    validate_population,
    validate_time,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model with force of infection beta*r*S*(I + eps*E)/N.

    ``latent_infectiousness`` (eps) is the relative infectiousness of exposed
    individuals during the incubation period; 0 means latent individuals do not
    transmit the disease.
    """

    def __init__(self, config=None):
        user_config = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_config)
        if "S0" not in user_config:
            cfg["S0"] = (
                validate_population(cfg["N"])
                - require_number("E0", cfg["E0"])
                - require_number("I0", cfg["I0"])
                - require_number("R0", cfg["R0"])
            )
        for key, value in cfg.items():
            setattr(self, key, value)
        self.validate()

    def validate(self):
        """Validate parameters and initial conditions."""
        self.N = validate_population(self.N)
        self.beta = require_non_negative("beta", self.beta)
        self.sigma = require_non_negative("sigma", self.sigma)
        self.gamma = require_positive("gamma", self.gamma)
        self.r = require_non_negative("r", self.r)
        self.latent_infectiousness = require_in_range(
            "latent_infectiousness", self.latent_infectiousness, 0.0, 1.0
        )
        validate_initial_conditions(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0},
        )
        self.days, self.dt = validate_time(self.days, self.dt)

    def run_simulation(self):
        """Integrate the SEIR model.

        Returns
        -------
        dict with "S", "E", "I", "R", "time" arrays and "R0_basic" (= beta*r/gamma).
        """
        self.validate()
        population, beta, r = self.N, self.beta, self.r
        sigma, gamma, eps = self.sigma, self.gamma, self.latent_infectiousness

        def deriv(y):
            s, e, i, _r = y
            force = beta * r * s * (i + eps * e) / population
            return np.array(
                [-force, force - sigma * e, sigma * e - gamma * i, gamma * i]
            )

        trajectory = integrate_rk4(
            deriv, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "time": np.arange(self.days + 1),
            "R0_basic": float(beta * r / gamma),
        }
