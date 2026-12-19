"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (infection force uses contact rate r):
    dS/dt = -beta*r*S*(I + k*E)/N
    dE/dt =  beta*r*S*(I + k*E)/N - sigma*E
    dI/dt =  sigma*E - gamma*I
    dR/dt =  gamma*I
k = latent_infectivity controls infectiousness during the incubation period
(k = 0 means exposed individuals are not infectious).
"""

import numpy as np

from models.common import (check_initial_conditions, check_number, check_positive,
                           check_time, is_finite_number, raise_if_errors, rk4_integrate)
from models.sir_model import basic_reproduction_number, BETA_MAX


def collect_seir_errors(cfg):
    """Return a list of parameter errors for the SEIR configuration."""
    errors = []
    check_positive(errors, "N", cfg["N"])
    check_number(errors, "beta", cfg["beta"], minimum=0.0, maximum=BETA_MAX)
    check_number(errors, "sigma", cfg["sigma"], minimum=0.0)
    check_number(errors, "gamma", cfg["gamma"], minimum=0.0)
    check_number(errors, "r", cfg["r"], minimum=0.0)
    check_number(errors, "latent_infectivity", cfg["latent_infectivity"], minimum=0.0,
                 maximum=1.0)
    check_initial_conditions(errors, cfg["N"], {
        "S0": cfg["S0"], "E0": cfg["E0"], "I0": cfg["I0"], "R0": cfg["R0"],
    })
    check_time(errors, cfg["days"], cfg["dt"])
    return errors


class SEIRModel:
    """Deterministic SEIR model with optional infectiousness during incubation."""

    DEFAULT_CONFIG = {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
        "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "latent_infectivity": 0.0,
    }

    def __init__(self, config=None):
        cfg = dict(self.DEFAULT_CONFIG)
        cfg.update(config or {})
        # Default S0 = N - E0 - I0 - R0 (i.e. N-1 for the PRD defaults)
        if cfg["S0"] is None and all(is_finite_number(cfg[k]) for k in ("N", "E0", "I0", "R0")):
            cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
        raise_if_errors(collect_seir_errors(cfg))
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])
        self.latent_infectivity = float(cfg["latent_infectivity"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.R0_basic = basic_reproduction_number(self.beta * self.r, self.gamma)

    def _rhs(self, y):
        """Right-hand side of the SEIR equations."""
        S, E, I, R = y
        force = self.beta * self.r * S * (I + self.latent_infectivity * E) / self.N
        progression = self.sigma * E
        recovery = self.gamma * I
        return np.array([-force, force - progression, progression - recovery, recovery])

    def run_simulation(self):
        """Run the simulation; returns daily arrays S, E, I, R, time and R0_basic."""
        traj = rk4_integrate(self._rhs, [self.S0, self.E0, self.I0, self.R0],
                             self.days, self.dt)
        return {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": self.R0_basic,
        }
