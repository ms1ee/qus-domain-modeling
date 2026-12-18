"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Dynamics (N = total population, r = contact rate):
    force = beta * r * S * (I + latent_infectiousness * E) / N
    dS/dt = -force
    dE/dt =  force - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
latent_infectiousness = 0 means exposed individuals are not infectious (standard SEIR);
a positive value lets exposed individuals transmit during the incubation period.
"""

import numpy as np

from models.integrator import rk4_integrate
from utils import (
    check_conservation,
    check_days,
    check_dt,
    check_non_negative,
    check_population_split,
    check_positive,
    check_range,
    merge_config,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,  # None -> N - E0 - I0 - R0 (PRD default S0 = N - 1)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_infectiousness": 0.0,
}
MAX_RATE = 100.0


class SEIRModel:
    """SEIR epidemic model with optional infectiousness during the latent period."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_range("beta", cfg["beta"], 0.0, MAX_RATE)
        self.sigma = check_range("sigma", cfg["sigma"], 0.0, MAX_RATE)
        self.gamma = check_range("gamma", cfg["gamma"], 0.0, MAX_RATE)
        self.r = check_range("r", cfg["r"], 0.0, 1e4)
        self.latent_infectiousness = check_range(
            "latent_infectiousness", cfg["latent_infectiousness"], 0.0, 1.0
        )
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        s0 = cfg["S0"]
        if s0 is None:
            s0 = self.N - self.E0 - self.I0 - self.R0
        self.S0 = check_non_negative("S0", s0)
        check_population_split(
            self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0}
        )
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.basic_reproduction_number = self.compute_basic_reproduction_number()

    def compute_basic_reproduction_number(self):
        """Return R0 = beta * r / gamma without dividing by zero."""
        if self.gamma > 0:
            return self.beta * self.r / self.gamma
        return float("inf") if self.beta * self.r > 0 else 0.0

    def _derivative(self, y):
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        force = self.beta * self.r * s * (i + self.latent_infectiousness * e) / self.N
        return np.array(
            [
                -force,
                force - self.sigma * e,
                self.sigma * e - self.gamma * i,
                self.gamma * i,
            ]
        )

    def run_simulation(self):
        """Run the simulation; returns arrays S, E, I, R, time and the scalar R0_basic."""
        traj = rk4_integrate(
            self._derivative, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        result = {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "R0_basic": float(self.basic_reproduction_number),
        }
        check_conservation(
            [result["S"], result["E"], result["I"], result["R"]], self.N, "SEIR"
        )
        return result
