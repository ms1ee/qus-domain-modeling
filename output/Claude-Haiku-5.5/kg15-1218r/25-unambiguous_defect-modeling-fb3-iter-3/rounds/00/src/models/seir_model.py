"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (rates per day):
    force = beta * r * S * (I + latent_infectivity * E) / N
    dS/dt = -force
    dE/dt =  force - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``latent_infectivity`` = 0 gives the classic model (no infectiousness during the
incubation period); a positive value lets exposed individuals transmit.
"""

import numpy as np

from models.numerics import (
    integrate_rk4_daily,
    merge_config,
    require_days,
    require_initial_within_population,
    require_non_negative,
    require_positive,
    require_time_step,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,          # None -> N - E0 - I0 - R0 (PRD: S0 = N - 1)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 0.1,
    "latent_infectivity": 0.0,
}


class SEIRModel:
    """Deterministic SEIR model with optional latent-period infectiousness."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_non_negative("sigma", cfg["sigma"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        self.r = require_non_negative("r", cfg["r"])
        self.latent_infectivity = require_non_negative(
            "latent_infectivity", cfg["latent_infectivity"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0_initial = require_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0_initial
        else:
            self.S0 = require_non_negative("S0", cfg["S0"])
        require_initial_within_population(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0_initial})
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number R0 = r * beta / gamma."""
        if self.gamma == 0:
            return float("inf")
        return self.r * self.beta / self.gamma

    def run_simulation(self):
        """Integrate the model.

        Returns numpy arrays "S", "E", "I", "R", "time" (one value per day from
        day 0 to ``days``) and the float "R0_basic".
        """
        factor = self.beta * self.r / self.N
        eps = self.latent_infectivity
        sigma, gamma = self.sigma, self.gamma

        def rhs(y):
            s, e, i, _ = y
            force = factor * s * (i + eps * e)
            return np.array([
                -force,
                force - sigma * e,
                sigma * e - gamma * i,
                gamma * i,
            ])

        traj = integrate_rk4_daily(
            rhs, [self.S0, self.E0, self.I0, self.R0_initial], self.days, self.dt)
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1),
            "R0_basic": float(self.basic_reproduction_number),
        }
