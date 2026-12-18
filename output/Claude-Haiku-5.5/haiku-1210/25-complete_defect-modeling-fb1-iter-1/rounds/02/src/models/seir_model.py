"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

from __future__ import annotations

from typing import Dict

import numpy as np

from .base import (
    check_population_balance,
    merge_config,
    require_days,
    require_dt,
    require_non_negative,
    require_population,
    require_positive,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model.

    dS/dt = -lambda*S, dE/dt = lambda*S - sigma*E, dI/dt = sigma*E - gamma*I,
    dR/dt = gamma*I, with lambda = beta*(I + latent_infectiousness*E)/N.

    ``latent_infectiousness`` is the relative infectiousness of exposed
    individuals during the incubation period (0 means exposed individuals
    are not infectious).
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_population("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.initial_recovered = require_non_negative("R0", cfg["R0"])
        self.latent_infectiousness = require_non_negative(
            "latent_infectiousness", cfg["latent_infectiousness"]
        )
        check_population_balance(
            self.S0 + self.E0 + self.I0 + self.initial_recovered,
            self.N,
            "SEIR initial state",
        )
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        susceptible, exposed, infectious, _ = y
        force = self.beta * (infectious + self.latent_infectiousness * exposed) / self.N
        new_infections = force * susceptible
        progression = self.sigma * exposed
        recovery = self.gamma * infectious
        return np.array(
            [-new_infections, new_infections - progression, progression - recovery, recovery]
        )

    def run_simulation(self) -> Dict[str, object]:
        """Run the simulation.

        Returns arrays "S", "E", "I", "R", "time" (day 0..days) and the float
        "R0_basic" = beta / gamma.
        """
        trajectory = rk4_integrate(
            self._derivatives,
            [self.S0, self.E0, self.I0, self.initial_recovered],
            self.days,
            self.dt,
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "R0_basic": float(self.basic_reproduction_number),
        }
