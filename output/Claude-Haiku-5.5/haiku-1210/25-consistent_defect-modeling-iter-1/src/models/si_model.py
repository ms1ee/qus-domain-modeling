"""Susceptible-Infectious (SI) model."""

import time

import numpy as np

from config import SI_DEFAULTS
from models.base_model import Model, merge_config
from models.validation import ParameterValidator


class SIModel(Model):
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N."""

    def __init__(self, config=None):
        cfg = merge_config(SI_DEFAULTS, config)
        self._validate(cfg)
        super().__init__("SI", int(cfg["days"]), float(cfg["dt"]))
        self.population = cfg["N"]
        self.beta = float(cfg["beta"])
        self.contact_rate = float(cfg["r"])
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]

    @staticmethod
    def _validate(cfg):
        """Raise ValueError if the configuration is invalid."""
        v = ParameterValidator("SIModel")
        v.check_population(cfg["N"])
        v.check_non_negative("beta", cfg["beta"])
        v.check_non_negative("r", cfg["r"])
        v.check_initial_conditions(cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"]})
        v.check_time_parameters(cfg["days"], cfg["dt"])
        v.raise_if_invalid()

    def _current_config(self):
        return {
            "N": self.population,
            "beta": self.beta,
            "r": self.contact_rate,
            "S0": self.S0,
            "I0": self.I0,
            "days": self.simulation_days,
            "dt": self.time_step,
        }

    def _rhs(self, y):
        s, i = y
        new_infections = self.beta * self.contact_rate * s * i / self.population
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the SI model.

        Returns:
            dict with "S" and "I" numpy arrays (one value per day, day 0..days).
        """
        self._validate(self._current_config())
        start = time.perf_counter()
        traj = self.integrate_daily(self._rhs, [self.S0, self.I0],
                                    int(self.simulation_days),
                                    float(self.time_step))
        self.last_run_time = time.perf_counter() - start
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
