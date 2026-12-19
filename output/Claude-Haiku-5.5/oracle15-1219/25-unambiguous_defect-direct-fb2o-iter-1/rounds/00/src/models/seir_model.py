"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

import logging

import numpy as np

from models._common import integrate_rk4, time_axis
from validation import (
    check_nonnegative,
    check_population_sum,
    check_positive,
    check_positive_int,
)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,          # None -> N - E0 - I0 - R0
    "E0": 0.0,
    "I0": 1.0,
    "R0": 0.0,
    "days": 180,
    "dt": 0.1,
    "latent_infectiousness": 0.0,  # 0: exposed individuals do not transmit
}


class SEIRModel:
    """SEIR model with transmission term beta * r * S * (I + eps * E) / N.

    ``latent_infectiousness`` (eps) controls how strongly exposed individuals
    transmit; the default 0 gives the standard SEIR model.
    """

    def __init__(self, config=None):
        """Create the model; ``config=None`` uses the PRD SEIR parameters.

        Raises:
            ValueError: for invalid parameters or inconsistent populations.
        """
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.r = check_nonnegative("r", cfg["r"])
        self.epsilon = check_nonnegative(
            "latent_infectiousness", cfg["latent_infectiousness"]
        )
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0_init = check_nonnegative("R0", cfg["R0"])
        if cfg["S0"] is None:
            cfg["S0"] = self.N - self.E0 - self.I0 - self.R0_init
        self.S0 = check_nonnegative("S0", cfg["S0"])
        check_population_sum(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0_init},
        )
        self.days = check_positive_int("days", cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        logger.debug("SEIR model configured: %s", cfg)

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number beta * r / gamma (inf if gamma == 0)."""
        if self.gamma == 0:
            return float("inf")
        return float(self.beta * self.r / self.gamma)

    def _derivative(self, state):
        """Return the time derivatives of [S, E, I, R]."""
        susceptible, exposed, infected, _ = state
        infection = (
            self.beta * self.r * susceptible
            * (infected + self.epsilon * exposed) / self.N
        )
        return np.array(
            [
                -infection,
                infection - self.sigma * exposed,
                self.sigma * exposed - self.gamma * infected,
                self.gamma * infected,
            ]
        )

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with numpy arrays "S", "E", "I", "R", "time" (day 0 .. days)
            and float "R0_basic".
        """
        trajectory = integrate_rk4(
            self._derivative,
            [self.S0, self.E0, self.I0, self.R0_init],
            self.days,
            self.dt,
        )
        return {
            "time": time_axis(self.days),
            "S": trajectory[:, 0],
            "E": trajectory[:, 1],
            "I": trajectory[:, 2],
            "R": trajectory[:, 3],
            "R0_basic": self.basic_reproduction_number,
        }
