"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

dS/dt = -beta * r * S * (I + epsilon * E) / N
dE/dt =  beta * r * S * (I + epsilon * E) / N - sigma * E
dI/dt =  sigma * E - gamma * I
dR/dt =  gamma * I

epsilon is the relative infectiousness of exposed (incubating) individuals.
epsilon = 0 gives the standard SEIR model. The basic reproduction number is
R0 = beta * r * (epsilon / sigma + 1 / gamma).

The system is integrated with scipy's adaptive LSODA solver (tight tolerances,
maximum step equal to dt) and sampled at every integer day. The total
population S+E+I+R is conserved by the equations and is not clamped.
"""

import numpy as np
from scipy.integrate import solve_ivp

from .common import (require_days, require_nonnegative, require_population_sum,
                     require_positive, require_time_step)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,       # None -> N - E0 - I0 - R0 (i.e. N-1 with the defaults)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 120,
    "dt": 1.0,
    "epsilon": 0.0,
}


class SEIRModel:
    """SEIR model with optional infectiousness during the incubation period."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.r = require_nonnegative("r", cfg["r"])
        self.epsilon = require_nonnegative("epsilon", cfg["epsilon"])
        self.E0 = require_nonnegative("E0", cfg["E0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.R0 = require_nonnegative("R0", cfg["R0"])
        s0 = cfg["S0"]
        if s0 is None:
            s0 = self.N - self.E0 - self.I0 - self.R0
        self.S0 = require_nonnegative("S0", s0)
        require_population_sum(self.N, {"S0": self.S0, "E0": self.E0,
                                        "I0": self.I0, "R0": self.R0})
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        self.R0_basic = self.beta * self.r * (self.epsilon / self.sigma + 1.0 / self.gamma)
        self.S = None
        self.E = None
        self.I = None
        self.R = None

    def _derivatives(self, t, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations (solve_ivp signature)."""
        s, e, i, _ = y
        force = self.beta * self.r * s * (i + self.epsilon * e) / self.N
        return np.array([-force,
                         force - self.sigma * e,
                         self.sigma * e - self.gamma * i,
                         self.gamma * i])

    def run_simulation(self) -> dict:
        """Run the simulation and return daily S, E, I, R and the basic R0."""
        y0 = np.array([self.S0, self.E0, self.I0, self.R0], dtype=float)
        t_eval = np.arange(self.days + 1, dtype=float)
        sol = solve_ivp(self._derivatives, (0.0, float(self.days)), y0,
                        method="LSODA", t_eval=t_eval, max_step=self.dt,
                        rtol=1e-8, atol=1e-10)
        if not sol.success or sol.y.shape[1] != self.days + 1:
            raise RuntimeError(f"SEIR integration failed: {sol.message}")
        traj = sol.y.T
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.R = traj[:, 3].copy()
        return {"S": self.S, "E": self.E, "I": self.I, "R": self.R,
                "time": np.arange(self.days + 1),
                "R0_basic": float(self.R0_basic)}
