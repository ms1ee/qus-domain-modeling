"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

import time

import numpy as np

from config import SEIR_DEFAULTS
from models.base_model import Model, merge_config
from models.validation import ParameterValidator


class SEIRModel(Model):
    """SEIR model with optional infectiousness during the latent period.

    Force of infection: lam = beta * r * (I + f*E) / N, where f = 1 if
    latent_infectious is True, else 0.
        dS/dt = -lam * S
        dE/dt = lam * S - sigma * E
        dI/dt = sigma * E - gamma * I
        dR/dt = gamma * I
    The basic reproduction number is beta*r*(1/gamma + f/sigma).
    """

    def __init__(self, config=None):
        cfg = merge_config(SEIR_DEFAULTS, config)
        self._validate(cfg)
        super().__init__("SEIR", int(cfg["days"]), float(cfg["dt"]))
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.contact_rate = float(cfg["r"])
        self.latent_infectious = bool(cfg["latent_infectious"])
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.initial_recovered = cfg["R0"]

    @staticmethod
    def _validate(cfg):
        v = ParameterValidator("SEIRModel")
        v.check_population(cfg["N"])
        v.check_non_negative("beta", cfg["beta"])
        v.check_non_negative("sigma", cfg["sigma"])
        v.check_non_negative("gamma", cfg["gamma"])
        v.check_non_negative("r", cfg["r"])
        v.check_bool("latent_infectious", cfg["latent_infectious"])
        v.check_initial_conditions(cfg["N"], {"S0": cfg["S0"], "E0": cfg["E0"],
                                              "I0": cfg["I0"], "R0": cfg["R0"]})
        v.check_time_parameters(cfg["days"], cfg["dt"])
        v.raise_if_invalid()

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number, safe for zero rates."""
        if self.beta == 0 or self.contact_rate == 0:
            return 0.0
        if self.gamma == 0:
            return float("inf")
        factor = 1.0 / self.gamma
        if self.latent_infectious:
            factor += (1.0 / self.sigma) if self.sigma > 0 else float("inf")
        return self.beta * self.contact_rate * factor

    def _current_config(self):
        return {
            "N": self.N,
            "beta": self.beta,
            "sigma": self.sigma,
            "gamma": self.gamma,
            "r": self.contact_rate,
            "S0": self.S0,
            "E0": self.E0,
            "I0": self.I0,
            "R0": self.initial_recovered,
            "days": self.simulation_days,
            "dt": self.time_step,
            "latent_infectious": self.latent_infectious,
        }

    def _rhs(self, y):
        s, e, i, _r = y
        infectious_pool = i + (e if self.latent_infectious else 0.0)
        force = self.beta * self.contact_rate * infectious_pool / self.N
        new_exposed = force * s
        progression = self.sigma * e
        recovery = self.gamma * i
        return np.array([-new_exposed,
                         new_exposed - progression,
                         progression - recovery,
                         recovery])

    def run_simulation(self):
        """Run the SEIR model.

        Returns:
            dict with "S", "E", "I", "R", "time" numpy arrays and the float
            "R0_basic" (basic reproduction number).
        """
        self._validate(self._current_config())
        start = time.perf_counter()
        traj = self.integrate_daily(
            self._rhs,
            [self.S0, self.E0, self.I0, self.initial_recovered],
            int(self.simulation_days),
            float(self.time_step),
        )
        self.last_run_time = time.perf_counter() - start
        days = int(self.simulation_days)
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
