"""Susceptible-Infectious-Recovered (SIR) model with parameter validation.

Equations (beta = transmission rate, gamma = recovery rate):
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

Basic reproduction number: R0 = beta / gamma.
gamma = 0 is an invalid boundary for the SIR model: there is no recovery,
so R0 would divide by zero. A clear ValueError is raised that points to the
SI model, which is the correct model for that case.
"""

import logging

import numpy as np

from .integrators import rk4_integrate
from .validation import (check_non_negative, check_population,
                         check_time_settings, is_finite_number, merge_config,
                         raise_on_errors)

logger = logging.getLogger(__name__)

MODEL_NAME = "SIR model"

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,       # None -> N - I0 - R0
    "I0": 1,
    "R0": 0,          # initial number of recovered individuals
    "days": 100,
    "dt": 1.0,
}


def _fill_default_s0(cfg):
    """Return a copy of cfg with S0 computed when it is None."""
    cfg = dict(cfg)
    if (cfg.get("S0") is None and is_finite_number(cfg.get("N"))
            and is_finite_number(cfg.get("I0"))
            and is_finite_number(cfg.get("R0"))):
        cfg["S0"] = cfg["N"] - cfg["I0"] - cfg["R0"]
    return cfg


def validate_sir_config(cfg):
    """Check the configuration and return a list of error messages.

    Missing keys take their default values. Detected anomaly types:
    non-numeric/non-finite values, non-positive population, negative beta,
    negative gamma, gamma = 0 (division by zero in R0 = beta/gamma),
    negative initial counts, inconsistent initial conditions
    (S0 + I0 + R0 != N), invalid simulation length and invalid time step.
    """
    cfg = _fill_default_s0(merge_config(DEFAULT_CONFIG, cfg))
    errors = []
    check_non_negative("beta", cfg["beta"], errors)
    if check_non_negative("gamma", cfg["gamma"], errors) and cfg["gamma"] == 0:
        errors.append("gamma must be greater than 0: with gamma = 0 there is "
                      "no recovery and R0 = beta/gamma is undefined; use the "
                      "SI model for this case")
    check_population(cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"],
                                "R0": cfg["R0"]}, errors)
    check_time_settings(cfg["days"], cfg["dt"], errors)
    return errors


class SIRModel:
    """SIR epidemic model integrated with RK4 and sampled once per day."""

    def __init__(self, config=None):
        cfg = _fill_default_s0(merge_config(DEFAULT_CONFIG, config))
        raise_on_errors(MODEL_NAME, validate_sir_config(cfg))

        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.gamma = cfg["gamma"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.basic_reproduction_number = self._compute_r0()

    def _compute_r0(self):
        """Return R0 = beta / gamma (gamma is validated to be positive)."""
        return self.beta / self.gamma

    def _current_config(self):
        """Return the present attribute values as a configuration dict."""
        return {"N": self.N, "beta": self.beta, "gamma": self.gamma,
                "S0": self.S0, "I0": self.I0, "R0": self.R0,
                "days": self.days, "dt": self.dt}

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with numpy arrays "time", "S", "I" and "R" (one value
        per day from day 0 to day ``days``).
        """
        raise_on_errors(MODEL_NAME, validate_sir_config(self._current_config()))
        N = float(self.N)
        beta = float(self.beta)
        gamma = float(self.gamma)

        def deriv(t, y):
            s, i, _ = y
            infection = beta * s * i / N
            recovery = gamma * i
            return np.array([-infection, infection - recovery, recovery])

        data = rk4_integrate(deriv, [self.S0, self.I0, self.R0],
                             self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": data[:, 0],
            "I": data[:, 1],
            "R": data[:, 2],
        }
