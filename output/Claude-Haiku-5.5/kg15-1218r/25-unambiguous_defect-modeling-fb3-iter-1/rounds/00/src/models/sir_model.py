"""Susceptible-Infectious-Recovered (SIR) epidemic model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
The basic reproduction number is R0 = beta / gamma.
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
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel(EpidemicModel):
    """SIR model.

    Config key ``R0`` is the *initial recovered count*; the basic reproduction
    number is stored in ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        if config is None or "S0" not in config:
            cfg["S0"] = cfg["N"] - cfg["I0"] - cfg["R0"]
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        # A zero recovery rate makes R0 undefined, so it is rejected explicitly.
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.initial_recovered = check_non_negative("R0", cfg["R0"])
        check_population_balance(self.S0 + self.I0 + self.initial_recovered, self.N)
        self.basic_reproduction_number = self.beta / self.gamma
        days, dt = check_time_settings(cfg["days"], cfg["dt"])
        super().__init__("SIR", days, dt)

    def _derivatives(self, state):
        """Right-hand side of the SIR system."""
        s, i, _ = state
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Integrate the model.

        Returns
        -------
        dict
            ``"S"``, ``"I"``, ``"R"``: arrays with one value per day.
        """
        initial = np.array([self.S0, self.I0, self.initial_recovered], dtype=float)
        trajectory = integrate_rk4(self._derivatives, initial, self.simulation_days, self.time_step)
        result = {
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
        for issue in check_result_consistency(result, self.N, keys=("S", "I", "R")):
            logger.warning("SIR model consistency issue: %s", issue)
        return result
