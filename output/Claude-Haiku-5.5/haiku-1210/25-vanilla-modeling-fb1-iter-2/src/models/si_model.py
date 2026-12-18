"""Susceptible-Infectious (SI) model.

Equations (contact rate r, transmission probability beta, total population N):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""
import numbers  # noqa: F401  (kept for explicit numeric type checks in extensions)

import numpy as np

from models.base_model import InfectiousDiseaseModel, merge_config
from numerics import rk4_integrate, sample_daily
from validation import (
    check_initial_conditions,
    check_non_negative,
    check_population,
    check_time_parameters,
    is_real,
    raise_if_invalid,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": None,      # None -> N - I0
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


def validate_si_config(cfg):
    """Return a list of validation error messages for an SI configuration."""
    errors = []
    check_population(cfg["N"], errors)
    check_non_negative("beta", cfg["beta"], errors)
    check_non_negative("r", cfg["r"], errors)
    check_initial_conditions(cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"]}, errors)
    check_time_parameters(cfg["days"], cfg["dt"], errors)
    return errors


class SIModel(InfectiousDiseaseModel):
    """Deterministic SI model integrated with RK4."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        if cfg["S0"] is None and is_real(cfg["N"]) and is_real(cfg["I0"]):
            cfg["S0"] = cfg["N"] - cfg["I0"]
        raise_if_invalid(validate_si_config(cfg), "SI model")
        super().__init__("SI", int(cfg["N"]), int(cfg["days"]))
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.dt = float(cfg["dt"])
        self.config = cfg

    def run_simulation(self):
        """Return {"time", "S", "I"} arrays with one value per day from day 0 to day `days`."""
        N = float(self.N)
        contact_transmission = self.beta * self.r

        def rhs(_t, y):
            s, i = y
            infection = contact_transmission * s * i / N
            return np.array([-infection, infection])

        _, states = rk4_integrate(rhs, [self.S0, self.I0], self.simulation_days, self.dt)
        daily = sample_daily(states, self.dt, self.simulation_days)
        return {
            "time": np.arange(self.simulation_days + 1, dtype=float),
            "S": daily[:, 0],
            "I": daily[:, 1],
        }
