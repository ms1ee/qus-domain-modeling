"""Susceptible-Infectious-Recovered (SIR) model with parameter validation.

Equations::

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

Boundary handling:

* gamma must be strictly positive: the basic reproduction number R0 = beta/gamma
  is undefined for gamma = 0, so such configurations are rejected with a clear
  error message (the SI model should be used for the no-recovery case).
* beta = 0 is valid (no transmission).
* Negative values, non-finite values, non-positive days, invalid time steps and
  inconsistent population / initial conditions raise ``ValueError`` with a
  specific message.

The population is closed, so S0 + I0 + R0 must equal N.
"""

import logging

import numpy as np

from .common import (
    TOLERANCE,
    basic_reproduction_number,
    check_days,
    check_dt,
    check_nonnegative,
    check_population,
    integrate_rk4,
)

LOGGER = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,          # initial number of recovered individuals
    "days": 100,
    "dt": 1.0,
}


def _check_gamma(value):
    """Validate the recovery rate: finite, non-negative and strictly positive."""
    gamma = check_nonnegative("gamma (recovery rate)", value)
    if gamma == 0:
        raise ValueError(
            "gamma (recovery rate) must be greater than 0: R0 = beta/gamma is undefined "
            "when gamma = 0; use the SI model for the no-recovery case"
        )
    return gamma


class SIRModel:
    """SIR epidemic model integrated with RK4 over a daily time grid."""

    def __init__(self, config=None):
        """Create the model, validating every parameter.

        Raises
        ------
        ValueError
            With a specific message for negative values, gamma = 0, out-of-range
            parameters, abnormal initial conditions (including S0+I0+R0 != N),
            incorrect time parameters or abnormal population values.
        """
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg

        # Population and initial conditions (negative / inconsistent values rejected).
        self.N, initial = check_population(
            cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"], "R0": cfg["R0"]}
        )
        total_initial = initial["S0"] + initial["I0"] + initial["R0"]
        if abs(total_initial - self.N) > TOLERANCE:
            raise ValueError(
                f"initial conditions must satisfy S0 + I0 + R0 = N for a closed "
                f"population: got {total_initial:g}, expected N={self.N:g}"
            )
        self.S0 = initial["S0"]
        self.I0 = initial["I0"]
        self.initial_recovered = initial["R0"]

        # Epidemiological rates.
        self.beta = check_nonnegative("beta (transmission rate)", cfg["beta"])
        self.gamma = _check_gamma(cfg["gamma"])

        # Time parameters.
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

    def basic_reproduction_number(self):
        """Return R0 = beta / gamma."""
        return basic_reproduction_number(self.beta, self.gamma)

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            ``"S"``, ``"I"`` and ``"R"``: numpy arrays with one value per day.
        """
        beta, gamma, population = self.beta, self.gamma, self.N

        def derivative(y):
            s_val, i_val, _r_val = y
            infection = beta * s_val * i_val / population
            return np.array([-infection, infection - gamma * i_val, gamma * i_val])

        result = integrate_rk4(
            derivative,
            [self.S0, self.I0, self.initial_recovered],
            self.days,
            self.dt,
        )
        return {
            "S": result[:, 0].copy(),
            "I": result[:, 1].copy(),
            "R": result[:, 2].copy(),
        }
