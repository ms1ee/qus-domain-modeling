"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Dynamics (beta: per-contact transmission, r: contact rate, sigma: E->I rate,
gamma: recovery rate, eps: relative infectiousness of exposed individuals)::

    lambda = beta * r * (I + eps * E) / N
    dS/dt = -lambda * S
    dE/dt =  lambda * S - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

With eps = 0 (default) exposed individuals are not infectious. The basic
reproduction number is R0 = beta * r * (eps / sigma + 1 / gamma), which
requires a strictly positive recovery rate.
"""

import numpy as np

from models.ode_utils import (check_nonnegative, check_positive,
                              check_population_split, check_time_settings,
                              integrate_ode)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 0.1,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """Deterministic SEIR model with optional infectiousness during incubation."""

    def __init__(self, config=None):
        user_config = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_config)

        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        # R0 involves 1/gamma, so a zero recovery rate is rejected as a parameter error.
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.r = check_nonnegative("r", cfg["r"])
        self.latent_infectiousness = check_nonnegative(
            "latent_infectiousness", cfg["latent_infectiousness"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0_initial = check_nonnegative("R0", cfg["R0"])
        default_s0 = self.N - self.E0 - self.I0 - self.R0_initial
        self.S0 = check_nonnegative("S0", user_config.get("S0", default_s0))
        check_population_split(self.N, S=self.S0, E=self.E0, I=self.I0,
                               R=self.R0_initial)
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])

    def basic_reproduction_number(self):
        """Return the basic reproduction number including latent infectiousness."""
        eps_term = self.latent_infectiousness / self.sigma
        return self.beta * self.r * (eps_term + 1.0 / self.gamma)

    def _rhs(self, t, y):
        """Right-hand side of the SEIR equations."""
        S, E, I, _ = y
        force = self.beta * self.r * (I + self.latent_infectiousness * E) / self.N
        infections = force * S
        return np.array([
            -infections,
            infections - self.sigma * E,
            self.sigma * E - self.gamma * I,
            self.gamma * I,
        ])

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays "time", "S", "E", "I", "R" of length days + 1
        and the float "R0_basic".
        """
        y = integrate_ode(self._rhs,
                          [self.S0, self.E0, self.I0, self.R0_initial],
                          self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": np.ascontiguousarray(y[:, 0]),
            "E": np.ascontiguousarray(y[:, 1]),
            "I": np.ascontiguousarray(y[:, 2]),
            "R": np.ascontiguousarray(y[:, 3]),
            "R0_basic": float(self.basic_reproduction_number()),
        }
