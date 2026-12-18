"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model.

Force of infection:  lambda = beta * r * (I + w * E) / N
    dS/dt = -lambda * S
    dE/dt =  lambda * S - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
w = 1 when exposed individuals are infectious during the incubation period,
w = 0 otherwise.  The basic reproduction number is
    R0 = beta * r * (w / sigma + 1 / gamma).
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
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 1.0,
    "include_latent_infectiousness": True,
}


class SEIRModel(EpidemicModel):
    """SEIR model with optional infectiousness during the latent period."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        if config is None or "S0" not in config:
            cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.r = check_non_negative("r", cfg["r"])
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0_initial = check_non_negative("R0", cfg["R0"])
        check_population_balance(self.S0 + self.E0 + self.I0 + self.R0_initial, self.N)
        self.include_latent_infectiousness = bool(cfg["include_latent_infectiousness"])
        self.latent_weight = 1.0 if self.include_latent_infectiousness else 0.0
        self.contact_rate = self.r
        self.basic_reproduction_number = self.beta * self.r * (
            self.latent_weight / self.sigma + 1.0 / self.gamma
        )
        days, dt = check_time_settings(cfg["days"], cfg["dt"])
        super().__init__("SEIR", days, dt)

    def _derivatives(self, state):
        """Right-hand side of the SEIR system."""
        s, e, i, _ = state
        force = self.beta * self.r * s * (i + self.latent_weight * e) / self.N
        return np.array([
            -force,
            force - self.sigma * e,
            self.sigma * e - self.gamma * i,
            self.gamma * i,
        ])

    def run_simulation(self):
        """Integrate the model.

        Returns
        -------
        dict
            ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"time"`` arrays and
            ``"R0_basic"`` (float).
        """
        initial = np.array([self.S0, self.E0, self.I0, self.R0_initial], dtype=float)
        trajectory = integrate_rk4(self._derivatives, initial, self.simulation_days, self.time_step)
        result = {
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "time": np.arange(self.simulation_days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
        for issue in check_result_consistency(result, self.N, keys=("S", "E", "I", "R")):
            logger.warning("SEIR model consistency issue: %s", issue)
        return result
