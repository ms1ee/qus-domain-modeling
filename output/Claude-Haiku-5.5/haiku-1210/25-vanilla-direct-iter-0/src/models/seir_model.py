"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

import numpy as np

from models.integrators import rk4_integrate
from validation import (fill_susceptible, is_real_number, raise_if_invalid,
                        validate_params)


class SEIRModel:
    """SEIR model with optional infectiousness during the incubation period.

    Force of infection: beta * r * S * (I + latent_infectivity * E) / N.
    latent_infectivity = 0 reproduces the standard SEIR model; values in (0, 1]
    allow exposed individuals to transmit.

    Config keys: N, beta, sigma, gamma, r, S0, E0, I0, R0, days, dt,
    latent_infectivity.
    """

    DEFAULT_CONFIG = {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": 9999, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "latent_infectivity": 0.0,
    }

    def __init__(self, config=None):
        user_cfg = dict(config or {})
        cfg = dict(self.DEFAULT_CONFIG)
        cfg.update(user_cfg)
        fill_susceptible(cfg, user_cfg, other_keys=("E0", "I0", "R0"))
        errors = validate_params(
            "SEIR", cfg,
            nonneg_keys=("beta", "sigma", "gamma", "r"),
            prob_keys=("latent_infectivity",),
            init_keys=("S0", "E0", "I0", "R0"),
        )
        gamma = cfg.get("gamma")
        if is_real_number(gamma) and gamma == 0:
            errors.append("[SEIR] division by zero: gamma = 0 makes R0 = beta*r/gamma "
                          "undefined; use a positive recovery rate")
        raise_if_invalid("SEIR", errors)

        self.config = cfg
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.R0_init = float(cfg["R0"])
        self.latent_infectivity = float(cfg["latent_infectivity"])
        self.days = int(round(cfg["days"]))
        self.dt = float(cfg["dt"])
        self.R0_basic = self.beta * self.r / self.gamma
        self.results = None

    def _derivatives(self, y):
        """Right-hand side of the SEIR equations."""
        s_val, e_val, i_val, _ = y
        force = self.beta * self.r * s_val * (i_val + self.latent_infectivity * e_val) / self.N
        progression = self.sigma * e_val
        recovery = self.gamma * i_val
        return [-force, force - progression, progression - recovery, recovery]

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays "S", "E", "I", "R", "time" (days+1 values each)
        and the float "R0_basic" = beta*r/gamma.
        """
        y0 = [self.S0, self.E0, self.I0, self.R0_init]
        traj = rk4_integrate(self._derivatives, y0, self.days, self.dt)
        self.results = {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.R0_basic),
        }
        return self.results
