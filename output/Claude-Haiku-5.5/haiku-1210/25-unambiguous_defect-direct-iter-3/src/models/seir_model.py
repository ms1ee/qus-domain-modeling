"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model.

Optional ``infectivity_E`` lets exposed (latent) individuals transmit with
a fraction of the infectiousness of infectious individuals.
"""

import math

import numpy as np

from models.numerics import (
    check_number,
    check_population,
    check_time_settings,
    rk4_integrate,
)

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
    "days": 120,
    "dt": 1.0,
    "infectivity_E": 0.0,
}


class SEIRModel:
    """Deterministic SEIR model integrated with RK4."""

    def __init__(self, config=None):
        """Create the model; ``config=None`` uses the PRD parameters."""
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.sigma = check_number("sigma", cfg["sigma"], minimum=0)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0)
        self.r = check_number("r", cfg["r"], minimum=0)
        self.infectivity_E = check_number("infectivity_E", cfg["infectivity_E"], minimum=0)
        self.E0 = check_number("E0", cfg["E0"], minimum=0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        self.R0 = check_number("R0 (initial recovered)", cfg["R0"], minimum=0)
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = check_number("S0", cfg["S0"], minimum=0)
        check_population(self.N, self.S0, self.E0, self.I0, self.R0)
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        self.S = None
        self.E = None
        self.I = None
        self.R = None

    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta*r*(1/gamma + infectivity_E/sigma)."""
        if self.gamma == 0.0:
            return math.inf
        value = self.beta * self.r / self.gamma
        if self.infectivity_E > 0.0:
            if self.sigma == 0.0:
                return math.inf
            value += self.beta * self.r * self.infectivity_E / self.sigma
        return value

    def _deriv(self, t, y):
        """Right-hand side of the SEIR system."""
        S, E, I, _ = y
        force = self.beta * self.r * S * (I + self.infectivity_E * E) / self.N
        onset = self.sigma * E
        recoveries = self.gamma * I
        return np.array([-force, force - onset, onset - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with arrays "S", "E", "I", "R", "time" and float "R0_basic".
        """
        traj = rk4_integrate(
            self._deriv, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        self.S = traj[:, 0]
        self.E = traj[:, 1]
        self.I = traj[:, 2]
        self.R = traj[:, 3]
        return {
            "S": self.S,
            "E": self.E,
            "I": self.I,
            "R": self.R,
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number()),
        }
