"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

    force = beta * r * S * (I + k * E) / N      (k = latent_infectiousness)
    dS/dt = -force
    dE/dt = force - sigma * E
    dI/dt = sigma * E - gamma * I
    dR/dt = gamma * I

With k = 0 exposed individuals are not infectious (standard SEIR).
Basic reproduction number: R0_basic = beta * r / gamma.
"""

import math

import numpy as np

from numerics import simulate_daily
from validation import (
    check_nonnegative,
    check_population,
    check_timing,
    is_real,
    raise_if_errors,
)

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
    "latent_infectiousness": 0.0,
}


def validate_seir_config(cfg):
    """Return a list of parameter errors for the SEIR configuration."""
    errors = check_population(
        cfg["N"],
        {"S0": cfg["S0"], "E0": cfg["E0"], "I0": cfg["I0"], "R0": cfg["R0"]},
    )
    for name in ("beta", "sigma", "gamma", "r", "latent_infectiousness"):
        errors += check_nonnegative(name, cfg[name])
    errors += check_timing(cfg["days"], cfg["dt"])
    return errors


class SEIRModel:
    """SEIR epidemic model with optional infectiousness during the latent period."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        if cfg["S0"] is None and all(
            is_real(cfg[k]) for k in ("N", "E0", "I0", "R0")
        ):
            cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
        raise_if_errors(validate_seir_config(cfg), "SEIR")
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])  # initial recovered count
        self.latent_infectiousness = float(cfg["latent_infectiousness"])
        self.days = int(round(cfg["days"]))
        self.dt = float(cfg["dt"])

    @property
    def basic_reproduction_number(self):
        """R0_basic = beta * r / gamma (infinite when gamma = 0, never raises)."""
        if self.gamma == 0:
            return math.inf
        return self.beta * self.r / self.gamma

    def _rhs(self, y):
        """Right-hand side of the SEIR equations."""
        S, E, I, _R = y
        force = self.beta * self.r * S * (I + self.latent_infectiousness * E) / self.N
        return np.array(
            [-force, force - self.sigma * E, self.sigma * E - self.gamma * I, self.gamma * I]
        )

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            "time", "S", "E", "I", "R" arrays (one value per day) and
            "R0_basic" (float).
        """
        daily = simulate_daily(
            self._rhs, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "time": np.arange(self.days + 1),
            "S": daily[:, 0].copy(),
            "E": daily[:, 1].copy(),
            "I": daily[:, 2].copy(),
            "R": daily[:, 3].copy(),
            "R0_basic": float(self.basic_reproduction_number),
        }
