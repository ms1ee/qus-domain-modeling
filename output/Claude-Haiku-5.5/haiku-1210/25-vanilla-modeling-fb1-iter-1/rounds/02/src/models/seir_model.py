"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

    dS/dt = -beta * r * S * (I + w * E) / N
    dE/dt =  beta * r * S * (I + w * E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

The weight w = ``latent_infectiousness`` is only applied when
``includes_latent_infectiousness`` is True; otherwise exposed individuals are
not infectious (w = 0). The basic reproduction number is beta * r / gamma.
"""

from __future__ import annotations

import time
from numbers import Real

import numpy as np

from models.common import integrate_ode, merge_config
from validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "days": 160,
    "dt": 0.1,
    "includes_latent_infectiousness": False,
    "latent_infectiousness": 0.5,
}


class SEIRModel:
    """SEIR epidemic model with optional infectiousness during the latent period."""

    OUTPUT_IMAGE = "SEIR_model_result.png"

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        # If only N is overridden, derive S0 so the population is conserved.
        if config is not None and "S0" not in config and isinstance(cfg["N"], Real):
            cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
        self.N = cfg["N"]
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.beta = cfg["beta"]
        self.sigma = cfg["sigma"]
        self.gamma = cfg["gamma"]
        self.r = cfg["r"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.includes_latent_infectiousness = bool(cfg["includes_latent_infectiousness"])
        self.latent_infectiousness = cfg["latent_infectiousness"]
        self.output_image = self.OUTPUT_IMAGE
        self.validate()
        self.basic_reproduction_number = float(self.beta) * float(self.r) / float(self.gamma)
        self.run_time = 0.0

    def validate(self) -> None:
        """Raise ValueError listing every anomaly in the SEIR configuration."""
        validator = ParameterValidator("seir_rules", "parameter_anomaly")
        validator.check_population(self.N)
        validator.check_range("beta", self.beta, 0.0, 10.0)
        validator.check_range("sigma", self.sigma, 0.0, 10.0)
        validator.check_range("gamma", self.gamma, 0.0, 10.0)
        validator.check_nonzero("gamma", self.gamma,
                                "the basic reproduction number R0 = beta*r/gamma")
        validator.check_range("r", self.r, 0.0, 1000.0)
        validator.check_range("latent_infectiousness", self.latent_infectiousness, 0.0, 1.0)
        validator.check_initial_conditions(self.N, {"S0": self.S0, "E0": self.E0,
                                                    "I0": self.I0, "R0": self.R0})
        validator.check_time(self.days, self.dt)
        validator.raise_if_invalid("SEIR")

    def run_simulation(self) -> dict:
        """Return arrays "time", "S", "E", "I", "R" and float "R0_basic"."""
        self.validate()
        start = time.perf_counter()
        N = float(self.N)
        beta = float(self.beta)
        sigma = float(self.sigma)
        gamma = float(self.gamma)
        r = float(self.r)
        weight = float(self.latent_infectiousness) if self.includes_latent_infectiousness else 0.0

        def rhs(_t, y):
            S, E, I, _R = y
            force = beta * r * S * (I + weight * E) / N
            return [-force, force - sigma * E, sigma * E - gamma * I, gamma * I]

        y = integrate_ode(rhs, [float(self.S0), float(self.E0), float(self.I0), float(self.R0)],
                          int(self.days), float(self.dt))
        self.run_time = time.perf_counter() - start
        return {
            "time": np.arange(int(self.days) + 1),
            "S": y[0],
            "E": y[1],
            "I": y[2],
            "R": y[3],
            "R0_basic": self.basic_reproduction_number,
            "run_time": self.run_time,
        }
