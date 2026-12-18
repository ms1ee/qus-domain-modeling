"""Susceptible-Infectious (SI) epidemic model.

Continuous-time equations (contact rate r, transmission probability beta):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import logging

import numpy as np

from models.base_model import EpidemicModel, integrate_rk4, merge_config
from validation import (
    check_non_negative,
    check_population_balance,
    check_positive,
    check_result_consistency,
    check_time_settings,
)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel(EpidemicModel):
    """SI model with population N, transmission rate beta and contact rate r."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        if config is None or "S0" not in config:
            cfg["S0"] = cfg["N"] - cfg["I0"]
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.r = check_non_negative("r", cfg["r"])
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        check_population_balance(self.S0 + self.I0, self.N)
        days, dt = check_time_settings(cfg["days"], cfg["dt"])
        super().__init__("SI", days, dt)

    def _derivatives(self, state):
        """Right-hand side of the SI system."""
        s, i = state
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Integrate the model.

        Returns
        -------
        dict
            ``"S"`` and ``"I"``: arrays with one value per day (day 0 .. days).
        """
        initial = np.array([self.S0, self.I0], dtype=float)
        trajectory = integrate_rk4(self._derivatives, initial, self.simulation_days, self.time_step)
        result = {"S": trajectory[:, 0].copy(), "I": trajectory[:, 1].copy()}
        for issue in check_result_consistency(result, self.N, keys=("S", "I")):
            logger.warning("SI model consistency issue: %s", issue)
        return result
