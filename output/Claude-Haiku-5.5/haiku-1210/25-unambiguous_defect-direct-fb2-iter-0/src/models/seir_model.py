"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

import numpy as np

from models.base import (integrate_rk4, require_nonnegative,
                         require_positive, require_time_settings)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 0.1,
    "infectiousness_E": 0.0,
}


class SEIRModel:
    """SEIR model with force of infection beta*r*(I + eps*E)*S/N.

    ``infectiousness_E`` (eps) sets how infectious exposed individuals are
    during the incubation period. Zero means no latent-period
    infectiousness. The basic reproduction number is
    beta*r*(1/gamma + eps/sigma).
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config is not None:
            cfg.update(config)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.r = require_nonnegative("r", cfg["r"])
        self.infectiousness_E = require_nonnegative(
            "infectiousness_E", cfg["infectiousness_E"])
        self.E0 = require_nonnegative("E0", cfg["E0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.R0_init = require_nonnegative("R0", cfg["R0"])
        s0_value = cfg.get("S0")
        if s0_value is None:
            s0_value = self.N - self.E0 - self.I0 - self.R0_init
        self.S0 = require_nonnegative("S0", s0_value)
        total = self.S0 + self.E0 + self.I0 + self.R0_init
        if abs(total - self.N) > 1e-6 * self.N:
            raise ValueError("S0 + E0 + I0 + R0 must equal N")
        self.days, self.dt = require_time_settings(cfg["days"], cfg["dt"])
        self.basic_reproduction_number = self.beta * self.r * (
            1.0 / self.gamma + self.infectiousness_E / self.sigma)

    def _derivative(self, t, y):
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        force = self.beta * self.r * s * (i + self.infectiousness_E * e) \
            / self.N
        incubation = self.sigma * e
        recovery = self.gamma * i
        return np.array([-force, force - incubation,
                         incubation - recovery, recovery])

    def run_simulation(self):
        """Integrate the model; returns S, E, I, R, time and R0_basic."""
        traj = integrate_rk4(self._derivative,
                             [self.S0, self.E0, self.I0, self.R0_init],
                             self.days, self.dt)
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
