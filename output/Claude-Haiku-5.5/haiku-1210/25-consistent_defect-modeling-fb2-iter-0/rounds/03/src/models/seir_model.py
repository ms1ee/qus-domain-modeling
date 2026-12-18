"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (Euler integration with step dt):
    force   = beta * r * (I + eps * E) / N      (eps = 0 unless latent infectiousness)
    dS/dt   = -force * S
    dE/dt   = +force * S - sigma * E
    dI/dt   = +sigma * E - gamma * I
    dR/dt   = +gamma * I
Basic reproduction number: R0 = beta * r * (1/gamma + eps/sigma).
"""

import logging

import numpy as np

from models.common import (check_compartments, merge_config, require_days,
                           require_nonnegative, require_number, require_positive,
                           steps_per_day)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_infectiousness": False,
    "latent_infectivity": 0.5,
}


class SEIRModel:
    """SEIR model with optional infectiousness during the latent period."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.name = "SEIR"
        self.N = require_positive("population N", cfg["N"])
        self.beta = require_nonnegative("transmission rate beta", cfg["beta"])
        self.sigma = require_positive("incubation-to-infection rate sigma", cfg["sigma"])
        self.gamma = require_nonnegative("recovery rate gamma", cfg["gamma"])
        self.r = require_nonnegative("contact rate r", cfg["r"])
        self.E0 = require_nonnegative("E0", cfg["E0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.initial_recovered = require_nonnegative("R0", cfg["R0"])
        s0 = cfg.get("S0")
        if s0 is None:
            s0 = self.N - self.E0 - self.I0 - self.initial_recovered
        self.S0 = require_nonnegative("S0", s0)
        check_compartments(self.N, {"S0": self.S0, "E0": self.E0,
                                    "I0": self.I0, "R0": self.initial_recovered})
        if not isinstance(cfg["latent_infectiousness"], bool):
            raise ValueError("latent_infectiousness must be a boolean")
        self.latentInfectiousnessEnabled = cfg["latent_infectiousness"]
        self.latent_infectivity = require_nonnegative("latent_infectivity",
                                                      cfg["latent_infectivity"])
        self.days = require_days(cfg["days"])
        self.simulationDays = self.days
        self.dt = require_number("time step dt", cfg["dt"])
        self.steps_per_day = steps_per_day(self.dt)

    @property
    def basic_reproduction_number(self) -> float:
        """Basic reproduction number, including latent-period infectiousness if enabled."""
        if self.gamma == 0:
            return float("inf")
        r0 = self.beta * self.r / self.gamma
        if self.latentInfectiousnessEnabled:
            r0 += self.beta * self.r * self.latent_infectivity / self.sigma
        return r0

    def run_simulation(self) -> dict:
        """Integrate the SEIR model.

        Returns numpy arrays "S", "E", "I", "R", "time" (one value per day,
        day 0 to ``days``) and the float "R0_basic".
        """
        h = 1.0 / self.steps_per_day
        eps = self.latent_infectivity if self.latentInfectiousnessEnabled else 0.0
        s_val, e_val, i_val, r_val = self.S0, self.E0, self.I0, self.initial_recovered
        size = self.days + 1
        s_out, e_out = np.empty(size), np.empty(size)
        i_out, r_out = np.empty(size), np.empty(size)
        s_out[0], e_out[0], i_out[0], r_out[0] = s_val, e_val, i_val, r_val
        for day in range(1, self.days + 1):
            for _ in range(self.steps_per_day):
                force = self.beta * self.r * (i_val + eps * e_val) / self.N
                new_exp = min(force * s_val * h, s_val)
                new_inf = min(self.sigma * e_val * h, e_val)
                new_rec = min(self.gamma * i_val * h, i_val)
                s_val -= new_exp
                e_val += new_exp - new_inf
                i_val += new_inf - new_rec
                r_val += new_rec
            s_out[day], e_out[day], i_out[day], r_out[day] = s_val, e_val, i_val, r_val
        logger.info("SEIR simulation finished: %d days (latent infectiousness=%s)",
                    self.days, self.latentInfectiousnessEnabled)
        return {
            "S": s_out,
            "E": e_out,
            "I": i_out,
            "R": r_out,
            "time": np.arange(size, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
