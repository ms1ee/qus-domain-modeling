"""Classic Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (contact rate r multiplies the transmission rate beta):
    force = r * beta * S * (I + e_inf * E) / N
    dS/dt = -force
    dE/dt =  force - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``e_infectiousness`` (default 0) is the relative infectiousness of exposed
individuals; 0 gives the standard model, 1 makes exposed people as infectious
as infectious ones. It is used by the latent-period comparison study.
Basic reproduction number: R0 = r*beta*(e_inf/sigma + 1/gamma).
"""

import numpy as np

from models.base import (integrate, is_number, raise_on_errors, validate_initial,
                         validate_population, validate_rate, validate_time)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "e_infectiousness": 0.0,
}


def validate_seir_config(cfg):
    """Return a list of error messages for an SEIR configuration."""
    errors = []
    errors += validate_population(cfg["N"])
    errors += validate_rate("beta", cfg["beta"])
    errors += validate_rate("sigma", cfg["sigma"])
    errors += validate_rate("gamma", cfg["gamma"])
    errors += validate_rate("r", cfg["r"])
    errors += validate_rate("e_infectiousness", cfg["e_infectiousness"], upper=1.0)
    errors += validate_time(cfg["days"], cfg["dt"])
    errors += validate_initial(cfg["N"], {"S0": cfg["S0"], "E0": cfg["E0"],
                                          "I0": cfg["I0"], "R0": cfg["R0"]})
    return errors


class SEIRModel:
    """Deterministic SEIR model integrated with RK4."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        if cfg["S0"] is None:
            if is_number(cfg["N"]):
                cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
        raise_on_errors(validate_seir_config(cfg))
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
        self.e_infectiousness = float(cfg["e_infectiousness"])

    def basic_reproduction_number(self):
        """Return the basic reproduction number, handling zero rates explicitly."""
        if self.gamma == 0:
            return float("inf")
        term = 1.0 / self.gamma
        if self.e_infectiousness > 0:
            if self.sigma == 0:
                return float("inf")
            term += self.e_infectiousness / self.sigma
        return self.r * self.beta * term

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            "time", "S", "E", "I", "R" numpy arrays (one value per day) and
            "R0_basic" (float).
        """
        def deriv(y):
            S, E, I, R = y
            force = self.r * self.beta * S * (I + self.e_infectiousness * E) / self.N
            return np.array([-force,
                             force - self.sigma * E,
                             self.sigma * E - self.gamma * I,
                             self.gamma * I])

        out = integrate(deriv, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": out[:, 0],
            "E": out[:, 1],
            "I": out[:, 2],
            "R": out[:, 3],
            "R0_basic": self.basic_reproduction_number(),
        }
