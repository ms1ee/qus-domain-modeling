"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (latent_infectiousness = epsilon, 0 by default):
    dS/dt = -beta * S * (I + eps * E) / N
    dE/dt =  beta * S * (I + eps * E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
"""
import numpy as np

from models.numerics import (check_nonnegative, check_population,
                             check_positive, check_time_settings, euler_daily)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR epidemic model integrated with an explicit Euler scheme."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config is not None:
            cfg.update(dict(config))
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = check_nonnegative(
                "S0", self.N - self.E0 - self.I0 - self.R0)
        else:
            self.S0 = check_nonnegative("S0", cfg["S0"])
        self.latent_infectiousness = check_nonnegative(
            "latent_infectiousness", cfg["latent_infectiousness"])
        if self.latent_infectiousness > 1.0:
            raise ValueError("latent_infectiousness must lie in [0, 1]")
        check_population(self.N, {"S0": self.S0, "E0": self.E0,
                                  "I0": self.I0, "R0": self.R0})
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])

    def _rhs(self, state):
        """Right-hand side of the SEIR equations."""
        susceptible, exposed, infectious, _recovered = state
        force = (self.beta * susceptible *
                 (infectious + self.latent_infectiousness * exposed) / self.N)
        progression = self.sigma * exposed
        recoveries = self.gamma * infectious
        return np.array([-force, force - progression,
                         progression - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation; returns daily S, E, I, R, time and R0_basic."""
        trajectory = euler_daily(self._rhs,
                                 [self.S0, self.E0, self.I0, self.R0],
                                 self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "R0_basic": float(self.beta / self.gamma),
        }
