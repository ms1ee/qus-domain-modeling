"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

    dS/dt = -lam
    dE/dt =  lam - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

with force of infection lam = beta * r * S * (I + latent_infectivity * E) / N.
``latent_infectivity`` = 0 means exposed individuals are not infectious; a
positive value makes the incubation period infectious (latent-period study).
"""

from __future__ import annotations

import numpy as np

from models.ode_utils import rk4_integrate
from validation import (check_compartments, check_days, check_dt,
                        check_nonnegative, check_positive, merge_config)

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
    "dt": 1.0,
    "latent_infectivity": 0.0,
}


class SEIRModel:
    """SEIR model with RK4 integration.

    With ``config=None`` the PRD parameters are used: N=10000, S0=N-1, E0=0,
    I0=1, R0=0 (initial recovered).
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.r = check_nonnegative("r", cfg["r"])
        self.latent_infectivity = check_nonnegative("latent_infectivity",
                                                    cfg["latent_infectivity"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.initial_recovered = check_nonnegative("R0 (initial recovered)", cfg["R0"])
        if cfg.get("S0") is None:
            self.S0 = self.N - self.E0 - self.I0 - self.initial_recovered
        else:
            self.S0 = check_nonnegative("S0", cfg["S0"])
        check_compartments(self.N, S=self.S0, E=self.E0, I=self.I0,
                           R=self.initial_recovered)
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

    @property
    def R0_basic(self) -> float:
        """Basic reproduction number beta * r / gamma."""
        return self.beta * self.r / self.gamma

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        s, e, i, rec = y
        force = self.beta * self.r * s * (i + self.latent_infectivity * e) / self.N
        progression = self.sigma * e
        recovery = self.gamma * i
        return np.array([-force, force - progression, progression - recovery, recovery])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns ``time``, ``S``, ``E``, ``I``, ``R`` arrays and ``R0_basic``.
        """
        traj = rk4_integrate(self._rhs,
                             [self.S0, self.E0, self.I0, self.initial_recovered],
                             self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "R0_basic": float(self.R0_basic),
        }
