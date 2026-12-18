"""Standard SEIR model with optional infectiousness during the latent period."""

import math

import numpy as np

from app_config import DEFAULT_PARAMETERS
from models._common import (integrate_daily, require_days, require_number,
                            require_population, require_time_step)


class SEIRModel:
    """SEIR model with mass-action transmission.

    The force of infection is r*beta*S*(I + eps*E)/N where eps = 1 when
    latent_infectious is True (exposed people are infectious) and 0 otherwise.

    dS/dt = -force
    dE/dt = force - sigma*E
    dI/dt = sigma*E - gamma*I
    dR/dt = gamma*I
    """

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = dict(DEFAULT_PARAMETERS["SEIR"])
        cfg.update(user)
        self.config = cfg
        self.N = require_number("N", cfg["N"], minimum=0, allow_equal=False)
        self.beta = require_number("transmission rate beta", cfg["beta"], minimum=0)
        self.sigma = require_number("incubation rate sigma", cfg["sigma"],
                                    minimum=0, allow_equal=False)
        self.gamma = require_number("recovery rate gamma", cfg["gamma"],
                                    minimum=0, allow_equal=False)
        self.r = require_number("contact rate r", cfg["r"], minimum=0)
        self.E0 = require_number("E0", cfg["E0"], minimum=0)
        self.I0 = require_number("I0", cfg["I0"], minimum=0)
        self.initial_R = require_number("R0 (initial recovered)", cfg["R0"], minimum=0)
        # If only N is overridden, the susceptible count follows N.
        if "S0" not in user:
            cfg["S0"] = self.N - self.E0 - self.I0 - self.initial_R
        self.S0 = require_number("S0", cfg["S0"], minimum=0)
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        self.latent_infectious = bool(cfg.get("latent_infectious", False))
        require_population(self.N, {"S0": self.S0, "E0": self.E0,
                                    "I0": self.I0, "R0": self.initial_R})

    def basic_reproduction_number(self):
        """Basic reproduction number for the configured model variant."""
        base = self.r * self.beta
        if self.latent_infectious:
            return base * (1.0 / self.sigma + 1.0 / self.gamma)
        return base / self.gamma

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays "S", "E", "I", "R", "time" (day 0..days),
        and the float "R0_basic".
        """
        eps = 1.0 if self.latent_infectious else 0.0
        coeff = self.r * self.beta

        def rhs(y):
            s, e, i, _ = y
            force = coeff * s * (i + eps * e) / self.N
            return np.array([-force,
                             force - self.sigma * e,
                             self.sigma * e - self.gamma * i,
                             self.gamma * i])

        traj = integrate_daily(rhs, [self.S0, self.E0, self.I0, self.initial_R],
                               self.days, self.dt)
        return {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number()),
        }
