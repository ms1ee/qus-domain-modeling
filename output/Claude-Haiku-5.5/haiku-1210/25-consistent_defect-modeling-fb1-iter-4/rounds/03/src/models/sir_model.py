"""Susceptible-Infectious-Recovered (SIR) model with parameter validation.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

Basic reproduction number: R0 = beta / gamma.
A recovery rate gamma = 0 is valid and reduces the model to an SI model.
"""

import logging

import numpy as np

from config import SIR_PARAMS
from models.numerics import merge_config, rk4_integrate
from models.validation import ParameterValidator

logger = logging.getLogger(__name__)

MAX_RATE = 10.0  # plausibility upper bound for per-day rates


class SIRModel:
    """Deterministic SIR epidemic model.

    Note: the config key ``R0`` is the initial number of recovered individuals.
    The basic reproduction number is available via ``basic_reproduction_number()``.
    """

    def __init__(self, config=None):
        cfg = merge_config(SIR_PARAMS, config, s0_others=("I0", "R0"))
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.gamma = cfg["gamma"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]  # initial recovered count
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.validate()

    def validate(self):
        """Detect parameter anomalies and raise ValueError with specific messages."""
        validator = ParameterValidator()
        validator.check_population(self.N)
        if validator.check_non_negative("beta", self.beta):
            validator.check_range("beta", self.beta, 0.0, MAX_RATE)
        if validator.check_non_negative("gamma", self.gamma):
            validator.check_range("gamma", self.gamma, 0.0, MAX_RATE)
        validator.check_initial_conditions(
            self.N, S0=self.S0, I0=self.I0, R0=self.R0
        )
        validator.check_closed_population(
            self.N, S0=self.S0, I0=self.I0, R0=self.R0
        )
        validator.check_time(self.days, self.dt)
        validator.raise_if_invalid()

    def basic_reproduction_number(self):
        """Return R0 = beta / gamma, with safe handling of gamma = 0.

        When gamma is 0 and beta > 0 the value is infinite (no recovery);
        when both are 0 there is no transmission and R0 = 0.
        """
        if self.gamma == 0:
            return float("inf") if self.beta > 0 else 0.0
        return float(self.beta) / float(self.gamma)

    def run_simulation(self):
        """Integrate the SIR system.

        Returns
        -------
        dict
            "S", "I", "R": numpy arrays with one value per day (day 0 .. days).
        """
        self.validate()
        if self.gamma == 0:
            logger.warning(
                "gamma=0: recovery is disabled, the SIR model reduces to an SI model."
            )
        N = float(self.N)
        beta = float(self.beta)
        gamma = float(self.gamma)

        def deriv(y):
            S, I, _ = y
            new_infections = beta * S * I / N
            recoveries = gamma * I
            return np.array([-new_infections, new_infections - recoveries, recoveries])

        traj = rk4_integrate(
            deriv, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
