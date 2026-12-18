"""Classic Susceptible-Infectious-Recovered (SIR) model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta / gamma (gamma = 0 gives an infinite R0,
the recovery term vanishes and the model reduces to the SI model).
"""

import logging

import numpy as np

from models.base import (integrate, is_number, raise_on_errors, validate_initial,
                         validate_population, validate_rate, validate_time)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}

# Rates are per-day probabilities-like quantities; values above 1 per day are
# treated as out of range.
BETA_UPPER_BOUND = 1.0
GAMMA_UPPER_BOUND = 1.0


def validate_sir_config(cfg):
    """Return a list of parameter-anomaly messages for an SIR configuration.

    Detected anomaly classes: non-numeric or non-finite values, negative
    rates/populations, out-of-range rates, abnormal initial conditions
    (sum != N, negative or zero infected count), incorrect time parameters
    and abnormal population values.
    """
    errors = []
    errors += validate_population(cfg["N"])
    errors += validate_rate("beta", cfg["beta"], upper=BETA_UPPER_BOUND)
    errors += validate_rate("gamma", cfg["gamma"], upper=GAMMA_UPPER_BOUND)
    errors += validate_time(cfg["days"], cfg["dt"])
    errors += validate_initial(cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"],
                                          "R0": cfg["R0"]})
    if is_number(cfg["I0"]) and cfg["I0"] == 0 and not errors:
        errors.append("abnormal initial condition: I0 = 0, no infected individuals "
                      "so the epidemic cannot start")
    return errors


class SIRModel:
    """Deterministic SIR model integrated with RK4."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        raise_on_errors(validate_sir_config(cfg))
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]  # initial number of recovered individuals
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])

    def basic_reproduction_number(self):
        """Return R0 = beta / gamma, handling gamma = 0 explicitly."""
        if self.gamma == 0:
            logger.warning("gamma=0: no recovery, R0 = beta/gamma is infinite; "
                           "the model reduces to the SI model.")
            return float("inf")
        return self.beta / self.gamma

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            "time", "S", "I", "R" numpy arrays, one value per day (day 0..days).
        """
        def deriv(y):
            S, I, R = y
            new_infections = self.beta * S * I / self.N
            return np.array([-new_infections,
                             new_infections - self.gamma * I,
                             self.gamma * I])

        out = integrate(deriv, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": out[:, 0],
            "I": out[:, 1],
            "R": out[:, 2],
        }
