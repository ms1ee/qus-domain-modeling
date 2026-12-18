"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (beta * r is the effective transmission rate, sigma the
incubation-to-infection rate, gamma the recovery rate):
    force  = beta * r * (I + eta * E) / N      (eta = infectiousness of E)
    dS/dt  = -force * S
    dE/dt  =  force * S - sigma * E
    dI/dt  =  sigma * E - gamma * I
    dR/dt  =  gamma * I

Basic reproduction number: R0 = beta * r / gamma.
"""

import logging
import math

import numpy as np

from .integrators import rk4_integrate
from .validation import (check_non_negative, check_population,
                         check_time_settings, is_finite_number, merge_config,
                         raise_on_errors)

logger = logging.getLogger(__name__)

MODEL_NAME = "SEIR model"

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,               # None -> N - E0 - I0 - R0 (N - 1 by default)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "exposed_infectiousness": 0.0,  # eta: 0 = exposed people do not transmit
}


def validate_seir_config(cfg):
    """Return a list of parameter error messages (empty when valid)."""
    errors = []
    check_non_negative("beta", cfg["beta"], errors)
    check_non_negative("sigma", cfg["sigma"], errors)
    check_non_negative("gamma", cfg["gamma"], errors)
    check_non_negative("r", cfg["r"], errors)
    check_non_negative("exposed_infectiousness",
                       cfg["exposed_infectiousness"], errors)
    check_population(cfg["N"], {"S0": cfg["S0"], "E0": cfg["E0"],
                                "I0": cfg["I0"], "R0": cfg["R0"]}, errors)
    check_time_settings(cfg["days"], cfg["dt"], errors)
    return errors


class SEIRModel:
    """SEIR epidemic model integrated with RK4 and sampled once per day."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        if (cfg["S0"] is None and is_finite_number(cfg["N"])
                and is_finite_number(cfg["E0"])
                and is_finite_number(cfg["I0"])
                and is_finite_number(cfg["R0"])):
            cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
        raise_on_errors(MODEL_NAME, validate_seir_config(cfg))

        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.sigma = cfg["sigma"]
        self.gamma = cfg["gamma"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.exposed_infectiousness = cfg["exposed_infectiousness"]

    def _current_config(self):
        """Return the present attribute values as a configuration dict."""
        return {"N": self.N, "beta": self.beta, "sigma": self.sigma,
                "gamma": self.gamma, "r": self.r, "S0": self.S0,
                "E0": self.E0, "I0": self.I0, "R0": self.R0,
                "days": self.days, "dt": self.dt,
                "exposed_infectiousness": self.exposed_infectiousness}

    def basic_reproduction_number(self):
        """Return R0 = beta * r / gamma (infinite when gamma = 0)."""
        if self.gamma == 0:
            logger.warning("gamma = 0: R0 is infinite.")
            return math.inf
        return self.beta * self.r / self.gamma

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with numpy arrays "time", "S", "E", "I", "R" (one value
        per day from day 0 to day ``days``) and the float "R0_basic".
        """
        cfg = self._current_config()
        raise_on_errors(MODEL_NAME, validate_seir_config(cfg))
        N = float(self.N)
        beta_r = float(self.beta) * float(self.r)
        sigma = float(self.sigma)
        gamma = float(self.gamma)
        eta = float(self.exposed_infectiousness)

        def deriv(t, y):
            s, e, i, _ = y
            force = beta_r * (i + eta * e) / N
            infection = force * s
            return np.array([-infection,
                             infection - sigma * e,
                             sigma * e - gamma * i,
                             gamma * i])

        data = rk4_integrate(deriv, [self.S0, self.E0, self.I0, self.R0],
                             self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": data[:, 0],
            "E": data[:, 1],
            "I": data[:, 2],
            "R": data[:, 3],
            "R0_basic": self.basic_reproduction_number(),
        }
