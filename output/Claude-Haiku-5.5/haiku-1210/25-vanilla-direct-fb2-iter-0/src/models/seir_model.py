"""SEIR (Susceptible-Exposed-Infectious-Recovered) model.

    lambda = beta * r * S * (I + E_infectivity * E) / N
    dS/dt = -lambda
    dE/dt =  lambda - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
    R0_basic = beta * r / gamma

E_infectivity = 0 means exposed individuals do not transmit; a value > 0 makes the
incubation period partially infectious (used for the latent-period comparison).
"""

from __future__ import annotations

import numpy as np

from common_utils import get_logger
from models._numerics import rk4_integrate
from models._validation import (
    check_initial_conditions,
    check_initial_value,
    check_non_negative,
    check_population,
    check_positive,
    check_rate,
    check_time,
    merge_config,
    resolve_s0,
)
from settings import SEIR_DEFAULTS

logger = get_logger()


class SEIRModel:
    """SEIR model. config=None uses the PRD parameters (N=10000, S0=N-1, E0=0, I0=1, R0=0)."""

    def __init__(self, config=None):
        cfg = merge_config(SEIR_DEFAULTS, config)
        self.N = check_population(cfg["N"])
        self.beta = check_rate("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.r = check_non_negative("r", cfg["r"])
        self.E_infectivity = check_rate("E_infectivity", cfg["E_infectivity"], upper=1.0)
        self.E0 = check_initial_value("E0", cfg["E0"])
        self.I0 = check_initial_value("I0", cfg["I0"])
        self.initial_recovered = check_initial_value("R0", cfg["R0"])
        self.S0 = resolve_s0(cfg, self.N, ["E0", "I0", "R0"], config)
        check_initial_conditions(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.initial_recovered},
        )
        self.days, self.dt = check_time(cfg["days"], cfg["dt"])
        self.R0_basic = float(self.beta * self.r / self.gamma)
        logger.debug("SEIR model initialised: R0_basic=%.4f", self.R0_basic)

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays 'time', 'S', 'E', 'I', 'R' and 'R0_basic'."""
        beta_eff = self.beta * self.r
        sigma, gamma, population = self.sigma, self.gamma, self.N
        eps = self.E_infectivity

        def rhs(y: np.ndarray) -> np.ndarray:
            s, e, i, _ = y
            infection = beta_eff * s * (i + eps * e) / population
            return np.array([-infection, infection - sigma * e, sigma * e - gamma * i, gamma * i])

        y0 = np.array([self.S0, self.E0, self.I0, self.initial_recovered], dtype=float)
        out = rk4_integrate(rhs, y0, self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": out[:, 0],
            "E": out[:, 1],
            "I": out[:, 2],
            "R": out[:, 3],
            "R0_basic": self.R0_basic,
        }
