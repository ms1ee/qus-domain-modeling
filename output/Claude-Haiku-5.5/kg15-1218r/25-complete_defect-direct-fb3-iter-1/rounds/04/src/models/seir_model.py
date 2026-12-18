"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations:
    dS/dt = -beta*(I + eps*E)*S/N
    dE/dt =  beta*(I + eps*E)*S/N - sigma*E
    dI/dt =  sigma*E - gamma*I
    dR/dt =  gamma*I
eps (config key latent_infectiousness) is the relative infectiousness of exposed
individuals during the incubation period; eps = 0 is the standard SEIR model.
"""

import numpy as np

from config import DEFAULT_SEIR_CONFIG
from models.common import (check_days, derive_susceptible, integrate_rk4,
                           merge_config, steps_per_day)
from validation import (check_nonnegative, check_positive,
                        check_population_balance)


class SEIRModel:
    """Deterministic SEIR model with optional infectiousness during incubation."""

    def __init__(self, config=None):
        user_config = {} if config is None else config
        cfg = merge_config(DEFAULT_SEIR_CONFIG, user_config)
        cfg = derive_susceptible(cfg, user_config, ("E0", "I0", "R0"))
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.latent_infectiousness = check_nonnegative(
            "latent_infectiousness", cfg.get("latent_infectiousness", 0.0)
        )
        self.S0 = check_nonnegative("S0", cfg["S0"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        check_population_balance(
            self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0}
        )
        self.days = check_days(cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        steps_per_day(self.dt)

    def basic_reproduction_number(self):
        """Return beta / gamma (the basic reproduction number as defined by the PRD)."""
        return self.beta / self.gamma

    def _derivatives(self, y):
        """Right-hand side of the SEIR equations for state y = [S, E, I, R]."""
        s, e, i, _r = y
        force = self.beta * (i + self.latent_infectiousness * e) * s / self.N
        progression = self.sigma * e
        recovery = self.gamma * i
        return np.array([-force, force - progression, progression - recovery, recovery])

    def run_simulation(self):
        """Run the simulation and return S, E, I, R, time and R0_basic."""
        y0 = [self.S0, self.E0, self.I0, self.R0]
        trajectory = integrate_rk4(self._derivatives, y0, self.days, self.dt)
        return {
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number()),
        }
