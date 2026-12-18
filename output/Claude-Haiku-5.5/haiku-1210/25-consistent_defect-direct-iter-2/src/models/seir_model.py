"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (contact rate r, exposed infectiousness epsilon):
    lambda = beta * r * (I + epsilon * E) * S / N
    dS/dt = -lambda
    dE/dt =  lambda - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

epsilon = 0 (default) means exposed individuals are not infectious.
"""

import numpy as np

from models.integrator import rk4_integrate
from models.validation import (
    check_non_negative,
    check_population,
    check_positive,
    check_range,
    check_time,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "exposed_infectiousness": 0.0,
}


def seir_basic_reproduction_number(beta, r, sigma, gamma, epsilon):
    """Basic reproduction number R0 = beta*r*(epsilon/sigma + 1/gamma).

    Handles zero or infinite durations without division errors.
    """
    contact = beta * r
    if contact == 0:
        return 0.0
    exposed_term = 0.0
    if epsilon > 0:
        exposed_term = float("inf") if sigma == 0 else epsilon / sigma
    infectious_term = float("inf") if gamma == 0 else 1.0 / gamma
    return contact * (exposed_term + infectious_term)


class SEIRModel:
    """Deterministic SEIR epidemic model integrated with RK4."""

    def __init__(self, config=None):
        user = dict(config) if config else {}
        cfg = {**DEFAULT_CONFIG, **user}

        self.N = check_positive("Total population N", cfg["N"])
        self.beta = check_non_negative("Transmission rate beta", cfg["beta"])
        self.sigma = check_non_negative("Incubation-to-infection rate sigma", cfg["sigma"])
        self.gamma = check_non_negative("Recovery rate gamma", cfg["gamma"])
        self.r = check_non_negative("Contact rate r", cfg["r"])
        self.exposed_infectiousness = check_range(
            "Exposed infectiousness", cfg["exposed_infectiousness"], 0.0, 1.0
        )

        self.E0 = check_non_negative("Initial exposed E0", cfg["E0"])
        self.I0 = check_non_negative("Initial infected I0", cfg["I0"])
        self.R0 = check_non_negative("Initial recovered R0", cfg["R0"])
        if "S0" in user:
            self.S0 = check_non_negative("Initial susceptible S0", user["S0"])
        else:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        check_population(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0},
        )
        self.days, self.dt = check_time(cfg["days"], cfg["dt"])

        self.config = cfg
        self.R0_basic = seir_basic_reproduction_number(
            self.beta, self.r, self.sigma, self.gamma, self.exposed_infectiousness
        )
        self.time = np.arange(self.days + 1, dtype=float)

    def _derivatives(self, y):
        """Right-hand side of the SEIR equations for state y = [S, E, I, R]."""
        s_val, e_val, i_val, _ = y
        force = self.beta * self.r * (i_val + self.exposed_infectiousness * e_val) * s_val / self.N
        progression = self.sigma * e_val
        recoveries = self.gamma * i_val
        return np.array([-force, force - progression, progression - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with numpy arrays "S", "E", "I", "R", "time" and float "R0_basic".
        """
        traj = rk4_integrate(
            self._derivatives, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        self.time = np.arange(self.days + 1, dtype=float)
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": self.time.copy(),
            "R0_basic": float(self.R0_basic),
        }
