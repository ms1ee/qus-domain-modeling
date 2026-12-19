"""Susceptible-Infectious-Recovered (SIR) model with parameter validation.

Equations::

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

Boundary handling:

* gamma = 0 is valid and turns the model into the SI model (no recovery).
* beta = 0 is valid (no transmission).
* days = 0 is valid and returns only the initial state.
* Negative values, non-finite values, non-integer days and inconsistent
  population / initial conditions raise ``ValueError`` with a specific message.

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


def _parse_days(value):
    """Return the simulation length; zero is a valid boundary, other values are checked."""
    if not isinstance(value, bool):
        try:
            if float(value) == 0.0:
                return 0
        except (TypeError, ValueError):
            pass
    return check_days(value)


class SIRModel:
    """SIR epidemic model integrated with RK4 over a daily time grid."""

    def __init__(self, config=None):
        """Create the model, validating every parameter.

        Raises
        ------
        ValueError
            With a specific message for negative values, out-of-range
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
        self.gamma = check_nonnegative("gamma (recovery rate)", cfg["gamma"])
        if self.gamma == 0:
            LOGGER.info("gamma=0: no recovery, the SIR model reduces to the SI model.")

        # Time parameters.
        self.days = _parse_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

    def basic_reproduction_number(self):
        """Return R0 = beta / gamma (infinite when gamma = 0 and beta > 0)."""
        return basic_reproduction_number(self.beta, self.gamma)

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            ``"S"``, ``"I"`` and ``"R"``: numpy arrays with one value per day
            (a single value when days = 0).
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
