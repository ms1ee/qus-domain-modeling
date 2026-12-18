"""Susceptible-Infectious-Recovered (SIR) model with parameter validation."""

import logging
import time

import numpy as np

from config import SIR_DEFAULTS
from models.base_model import Model, merge_config
from models.validation import ParameterValidator

logger = logging.getLogger(__name__)


class SIRModel(Model):
    """SIR model: dS/dt = -beta*S*I/N, dI/dt = beta*S*I/N - gamma*I, dR/dt = gamma*I.

    The config key "R0" is the initial number of recovered individuals.
    The basic reproduction number is beta/gamma (inf when gamma == 0).
    """

    def __init__(self, config=None):
        cfg = merge_config(SIR_DEFAULTS, config)
        self._validate(cfg)
        super().__init__("SIR", int(cfg["days"]), float(cfg["dt"]))
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.initial_recovered = cfg["R0"]
        self.warnings = self._collect_warnings(self.beta, self.gamma)
        for note in self.warnings:
            logger.warning("SIRModel: %s", note)

    @staticmethod
    def _validate(cfg):
        """Raise ValueError with a clear message for every parameter anomaly."""
        v = ParameterValidator("SIRModel")
        v.check_population(cfg["N"])
        v.check_non_negative("beta", cfg["beta"])
        v.check_non_negative("gamma", cfg["gamma"])
        v.check_initial_conditions(cfg["N"], {"S0": cfg["S0"],
                                              "I0": cfg["I0"],
                                              "R0": cfg["R0"]})
        v.check_time_parameters(cfg["days"], cfg["dt"])
        v.raise_if_invalid()

    @staticmethod
    def _collect_warnings(beta, gamma):
        notes = []
        if gamma == 0:
            notes.append("gamma=0 disables recovery: the model reduces to SI; "
                         "R0=beta/gamma is undefined and is reported as inf")
        if beta == 0:
            notes.append("beta=0: no transmission occurs")
        return notes

    @property
    def basic_reproduction_number(self):
        """R0 = beta / gamma; returns inf when gamma is zero (no division)."""
        if self.gamma == 0:
            return float("inf")
        return self.beta / self.gamma

    def _current_config(self):
        return {
            "N": self.N,
            "beta": self.beta,
            "gamma": self.gamma,
            "S0": self.S0,
            "I0": self.I0,
            "R0": self.initial_recovered,
            "days": self.simulation_days,
            "dt": self.time_step,
        }

    def _rhs(self, y):
        s, i, _r = y
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Run the SIR model.

        Returns:
            dict with "S", "I", "R" numpy arrays (one value per day, day 0..days).

        Raises:
            ValueError: if the parameters were changed to invalid values.
        """
        self._validate(self._current_config())
        start = time.perf_counter()
        traj = self.integrate_daily(
            self._rhs,
            [self.S0, self.I0, self.initial_recovered],
            int(self.simulation_days),
            float(self.time_step),
        )
        self.last_run_time = time.perf_counter() - start
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy(), "R": traj[:, 2].copy()}
