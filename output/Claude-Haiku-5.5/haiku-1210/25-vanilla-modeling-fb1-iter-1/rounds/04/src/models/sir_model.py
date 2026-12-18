"""Susceptible-Infectious-Recovered (SIR) model.

Frequency-dependent form with basic reproduction number R0 = beta / gamma:

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

Config key ``R0`` is the initial recovered count (not the reproduction number);
the reproduction number is stored in ``basic_reproduction_number``.
"""

from __future__ import annotations

import time
from numbers import Real

import numpy as np

from models.common import integrate_ode, merge_config
from validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR epidemic model with parameter validation and edge-case handling."""

    OUTPUT_IMAGE = "SIR_model_result.png"

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        # If S0 is not given, derive it so that S0 + I0 + R0 = N (population conserved).
        if config is not None and "S0" not in config and isinstance(cfg["N"], Real):
            cfg["S0"] = cfg["N"] - cfg["I0"] - cfg["R0"]
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.gamma = cfg["gamma"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.output_image = self.OUTPUT_IMAGE
        self.validate()
        # Safe: validate() guarantees gamma is a finite, non-zero number.
        self.basic_reproduction_number = float(self.beta) / float(self.gamma)
        self.run_time = 0.0

    def validate(self) -> None:
        """Raise ValueError listing every anomaly in the SIR configuration.

        Rate bounds: beta and gamma are per-day rates in [0, 1]; gamma must be
        non-zero because R0 = beta/gamma is undefined otherwise.
        """
        validator = ParameterValidator("sir_rules", "parameter_anomaly")
        validator.check_population(self.N)
        validator.check_range("beta", self.beta, 0.0, 1.0)
        validator.check_range("gamma", self.gamma, 0.0, 1.0)
        validator.check_nonzero("gamma", self.gamma,
                                "the basic reproduction number R0 = beta/gamma")
        validator.check_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        validator.check_time(self.days, self.dt)
        validator.raise_if_invalid("SIR")

    def run_simulation(self) -> dict:
        """Return arrays "time", "S", "I", "R" plus "R0_basic" (beta/gamma)."""
        self.validate()
        start = time.perf_counter()
        N = float(self.N)
        beta = float(self.beta)
        gamma = float(self.gamma)

        def rhs(_t, y):
            S, I, _R = y
            infection = beta * S * I / N
            return [-infection, infection - gamma * I, gamma * I]

        y = integrate_ode(rhs, [float(self.S0), float(self.I0), float(self.R0)],
                          int(self.days), float(self.dt))
        self.run_time = time.perf_counter() - start
        return {
            "time": np.arange(int(self.days) + 1),
            "S": y[0],
            "I": y[1],
            "R": y[2],
            "R0_basic": self.basic_reproduction_number,
            "run_time": self.run_time,
        }
