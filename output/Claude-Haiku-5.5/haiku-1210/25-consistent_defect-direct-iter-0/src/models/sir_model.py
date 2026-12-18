"""Susceptible-Infectious-Recovered (SIR) model with parameter validation.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

Basic reproduction number: R0 = beta / gamma.  gamma = 0 is valid and reduces
the model to the SI dynamics (infinite R0 when beta > 0).
"""

import math

import numpy as np

from models._integrator import integrate
from models._validation import (
    check_initial_conditions,
    check_population,
    check_rate,
    check_time,
    derive_susceptible,
    raise_if_errors,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


def validate_sir_config(cfg):
    """Return a list of validation error messages for an SIR configuration."""
    errors = []
    check_population(cfg.get("N"), errors)
    check_rate("beta", cfg.get("beta"), errors)
    check_rate("gamma", cfg.get("gamma"), errors)
    check_time(cfg.get("days"), cfg.get("dt"), errors)
    check_initial_conditions(
        {"S0": cfg.get("S0"), "I0": cfg.get("I0"), "R0": cfg.get("R0")},
        cfg.get("N"),
        errors,
    )
    return errors


class SIRModel:
    """SIR epidemic model.

    ``R0`` in the configuration is the initial number of recovered people;
    the basic reproduction number is available via
    :meth:`basic_reproduction_number`.
    """

    def __init__(self, config=None):
        user = dict(config) if config else {}
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)
        derive_susceptible(cfg, user, ["I0", "R0"])
        self.config = cfg
        self._load()
        self.validate()

    def _load(self):
        """Copy configuration values to attributes with the same names."""
        for key in DEFAULT_CONFIG:
            setattr(self, key, self.config[key])

    def validate(self):
        """Raise ValueError listing every parameter anomaly found."""
        cfg = {key: getattr(self, key) for key in DEFAULT_CONFIG}
        raise_if_errors(validate_sir_config(cfg), "SIRModel")

    def basic_reproduction_number(self):
        """Return R0 = beta / gamma, handling gamma = 0 without division errors."""
        if self.gamma == 0:
            return math.inf if self.beta > 0 else 0.0
        return float(self.beta) / float(self.gamma)

    def _rhs(self, y):
        """Right-hand side of the SIR system."""
        S, I, _ = y
        infection = self.beta * S * I / self.N
        recovery = self.gamma * I
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Run the simulation and return daily S, I, R arrays."""
        self.validate()
        y0 = np.array([self.S0, self.I0, self.R0], dtype=float)
        y = integrate(self._rhs, y0, int(self.days), float(self.dt))
        return {
            "time": np.arange(int(self.days) + 1, dtype=float),
            "S": y[:, 0].copy(),
            "I": y[:, 1].copy(),
            "R": y[:, 2].copy(),
        }
