"""Susceptible-Infected-Recovered (SIR) model with parameter validation."""

import logging

import numpy as np

from .common import (
    check_non_negative,
    check_population,
    check_positive,
    check_rate_range,
    check_time_parameters,
    merge_config,
    rk4_integrate,
    safe_ratio,
)

logger = logging.getLogger(__name__)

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

MAX_PLAUSIBLE_RATE = 100.0


class SIRModel:
    """SIR model with frequency-dependent transmission beta * S * I / N.

    ``R0`` in the config is the initial recovered count; the basic
    reproduction number beta / gamma is stored in ``basic_reproduction_number``.
    gamma = 0 is valid and reduces the model to the SI model (R0 is infinite).
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        # Population and rates (negative values, out-of-range values and
        # invalid population sizes are all rejected here with clear messages).
        self.N = check_positive("N", cfg["N"])
        self.beta = check_rate_range("beta", cfg["beta"], MAX_PLAUSIBLE_RATE)
        self.gamma = check_rate_range("gamma", cfg["gamma"], MAX_PLAUSIBLE_RATE)
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0_init = check_non_negative("R0", cfg["R0"])
        # Initial-condition consistency (abnormal initial conditions).
        check_population(self.N, S=self.S0, I=self.I0, R=self.R0_init)
        # Time parameters (incorrect time parameters).
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])

        self.basic_reproduction_number = self.compute_r0()
        if self.gamma == 0:
            logger.warning(
                "gamma = 0: no recovery occurs, the SIR model reduces to the SI model; "
                "R0 is infinite."
            )

    def compute_r0(self) -> float:
        """Basic reproduction number beta / gamma without division-by-zero errors."""
        return safe_ratio(self.beta, self.gamma)

    def _deriv(self, y):
        """Right-hand side of the SIR system."""
        S, I, _ = y
        infection = self.beta * S * I / self.N
        return np.array([-infection, infection - self.gamma * I, self.gamma * I])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns
        -------
        dict with numpy arrays "S", "I", "R", one value per day from day 0 to ``days``.
        """
        out = rk4_integrate(
            self._deriv, [self.S0, self.I0, self.R0_init], self.days, self.dt
        )
        return {"S": out[:, 0].copy(), "I": out[:, 1].copy(), "R": out[:, 2].copy()}
