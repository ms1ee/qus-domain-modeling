"""Standard Susceptible-Exposed-Infectious-Recovered (SEIR) model (PRD Section 2.1)."""

import math

import numpy as np

from models.integrator import integrate
from validation import require_days, require_range, require_time_step

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 0.5,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model with contact-based transmission beta * r.

    ``latent_infectiousness`` (epsilon, default 0) lets exposed individuals transmit
    with relative infectiousness epsilon; epsilon = 0 gives the standard SEIR model.
    The config key "R0" is the initial recovered count; the basic reproduction number
    is returned as "R0_basic" by run_simulation.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = require_range("N", cfg["N"], low=1)
        self.beta = require_range("beta", cfg["beta"], low=0)
        self.sigma = require_range("sigma", cfg["sigma"], low=0)
        self.gamma = require_range("gamma", cfg["gamma"], low=0)
        self.r = require_range("r", cfg["r"], low=0)
        self.latent_infectiousness = require_range(
            "latent_infectiousness", cfg.get("latent_infectiousness", 0.0), low=0)
        self.E0 = require_range("E0", cfg["E0"], low=0)
        self.I0 = require_range("I0", cfg["I0"], low=0)
        self.initial_recovered = require_range("R0", cfg["R0"], low=0)
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.initial_recovered
        else:
            self.S0 = require_range("S0", cfg["S0"], low=0)
        total = self.S0 + self.E0 + self.I0 + self.initial_recovered
        if total > self.N * (1 + 1e-9):
            raise ValueError(f"initial compartments sum to {total}, exceeding N = {self.N}")
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])

    @property
    def basic_reproduction_number(self):
        """R0 = beta*r*(epsilon/sigma + 1/gamma); reduces to beta*r/gamma when epsilon=0."""
        contact = self.beta * self.r
        if contact == 0:
            return 0.0
        if self.gamma == 0:
            return math.inf
        if self.latent_infectiousness == 0:
            latent_term = 0.0
        elif self.sigma == 0:
            return math.inf
        else:
            latent_term = self.latent_infectiousness / self.sigma
        return contact * (latent_term + 1.0 / self.gamma)

    def _rhs(self, t, y):
        """Right-hand side of the SEIR system."""
        s_val, e_val, i_val, _ = y
        force = self.beta * self.r * (i_val + self.latent_infectiousness * e_val) * s_val / self.N
        return np.array([
            -force,
            force - self.sigma * e_val,
            self.sigma * e_val - self.gamma * i_val,
            self.gamma * i_val,
        ])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with numpy arrays "S", "E", "I", "R", "time" (day index, one value per
            day from 0 to days) and "R0_basic" (float basic reproduction number).
        """
        traj = integrate(self._rhs,
                         [self.S0, self.E0, self.I0, self.initial_recovered],
                         self.days, self.dt)
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
