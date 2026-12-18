"""SEIR (Susceptible-Exposed-Infectious-Recovered) model with contact rate r."""

import math

import numpy as np

from models._common import (check_population, check_rates, check_time_parameters,
                            derive_susceptible, integrate_ode, merge_config,
                            raise_on_errors)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,       # derived as N - E0 - I0 - R0 (= 9999 by default)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
}


def validate_seir_config(cfg):
    """Raise ValueError describing every invalid SEIR parameter."""
    errors = []
    check_rates({"beta": cfg.get("beta"), "sigma": cfg.get("sigma"),
                 "gamma": cfg.get("gamma"), "r": cfg.get("r")}, errors)
    check_time_parameters(cfg.get("days"), cfg.get("dt"), errors)
    check_population(cfg.get("N"),
                     {"S": cfg.get("S0"), "E": cfg.get("E0"),
                      "I": cfg.get("I0"), "R": cfg.get("R0")}, errors)
    raise_on_errors("SEIR", errors)


def _seir_rhs(y, t, N, beta, sigma, gamma, r):
    """SEIR right-hand side; infection force beta*r*S*I/N."""
    S, E, I, R = y
    new_infections = beta * r * S * I / N
    return [-new_infections,
            new_infections - sigma * E,
            sigma * E - gamma * I,
            gamma * I]


class SEIRModel:
    """Deterministic SEIR model integrated with odeint."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        derive_susceptible(cfg, ["E0", "I0", "R0"])
        validate_seir_config(cfg)
        for key, value in cfg.items():
            setattr(self, key, value)

    def _current_config(self):
        return {key: getattr(self, key) for key in DEFAULT_CONFIG}

    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta*r/gamma (infinite when gamma=0)."""
        if float(self.gamma) == 0.0:
            return math.inf
        return float(self.beta) * float(self.r) / float(self.gamma)

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays "S", "E", "I", "R", "time" (day 0..days) and the float
        "R0_basic".
        """
        validate_seir_config(self._current_config())
        sol = integrate_ode(
            _seir_rhs, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt,
            args=(float(self.N), float(self.beta), float(self.sigma),
                  float(self.gamma), float(self.r)),
        )
        return {
            "S": np.asarray(sol[:, 0]),
            "E": np.asarray(sol[:, 1]),
            "I": np.asarray(sol[:, 2]),
            "R": np.asarray(sol[:, 3]),
            "time": np.arange(sol.shape[0], dtype=float),
            "R0_basic": float(self.basic_reproduction_number()),
        }
