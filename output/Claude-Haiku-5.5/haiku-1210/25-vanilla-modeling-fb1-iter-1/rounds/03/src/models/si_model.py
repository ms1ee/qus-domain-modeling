"""Susceptible-Infectious (SI) model.

Equations (contact rate r, transmission rate beta, total population N):

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

from __future__ import annotations

import time
from numbers import Real

import numpy as np

from models.common import integrate_ode, merge_config
from validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """SI epidemic model simulated with an adaptive ODE solver."""

    OUTPUT_IMAGE = "SI_model_result.png"

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        # If S0 is not given, derive it so that S0 + I0 = N (population conserved).
        if config is not None and "S0" not in config and isinstance(cfg["N"], Real):
            cfg["S0"] = cfg["N"] - cfg["I0"]
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.output_image = self.OUTPUT_IMAGE
        self.run_time = 0.0
        self.validate()

    def validate(self) -> None:
        """Raise ValueError describing every invalid parameter."""
        validator = ParameterValidator("si_rules", "parameter_anomaly")
        validator.check_population(self.N)
        validator.check_range("beta", self.beta, 0.0, 10.0)
        validator.check_range("r", self.r, 0.0, 1000.0)
        validator.check_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0})
        validator.check_time(self.days, self.dt)
        validator.raise_if_invalid("SI")

    def run_simulation(self) -> dict:
        """Return a dict with arrays "time", "S", "I" (one value per day, day 0 to days)."""
        self.validate()
        start = time.perf_counter()
        N = float(self.N)
        beta = float(self.beta)
        r = float(self.r)

        def rhs(_t, y):
            new_infections = beta * r * y[0] * y[1] / N
            return [-new_infections, new_infections]

        y = integrate_ode(rhs, [float(self.S0), float(self.I0)], int(self.days), float(self.dt))
        self.run_time = time.perf_counter() - start
        return {
            "time": np.arange(int(self.days) + 1),
            "S": y[0],
            "I": y[1],
            "run_time": self.run_time,
        }
