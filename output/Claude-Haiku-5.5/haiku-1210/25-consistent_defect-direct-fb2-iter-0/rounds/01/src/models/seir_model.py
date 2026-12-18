"""Susceptible-Exposed-Infectious-Recovered (SEIR) model with contact rate r.

    dS/dt = -beta * r * S * I / N
    dE/dt =  beta * r * S * I / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
"""

import math

import numpy as np

from models.integrator import rk4_integrate
from models.validation import (
    check_initial,
    check_population,
    check_rate,
    check_time,
    check_totals,
    raise_if_errors,
)


def _default_config():
    """PRD parameters: N=10000, S0=N-1, E0=0, I0=1, R0=0."""
    n = 10000
    return {
        "N": n,
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "r": 20,
        "S0": n - 1,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 160,
        "dt": 0.1,
    }


def validate_seir_parameters(config):
    """Return a list of human readable parameter errors (empty if valid)."""
    errors = []
    n_ok = check_population(config["N"], errors)
    check_rate("beta", config["beta"], errors)
    check_rate("sigma", config["sigma"], errors)
    check_rate("gamma", config["gamma"], errors)
    check_rate("r", config["r"], errors)
    init_ok = all([
        check_initial("S0", config["S0"], errors),
        check_initial("E0", config["E0"], errors),
        check_initial("I0", config["I0"], errors),
        check_initial("R0", config["R0"], errors),
    ])
    check_time(config["days"], config["dt"], errors)
    if n_ok and init_ok:
        check_totals(
            config["N"],
            {"S0": config["S0"], "E0": config["E0"],
             "I0": config["I0"], "R0": config["R0"]},
            errors,
        )
    return errors


def basic_reproduction(beta, r, gamma):
    """R0 = beta * r / gamma; infinite when gamma = 0 (no division error)."""
    if gamma == 0:
        return math.inf if beta * r > 0 else math.nan
    return beta * r / gamma


class SEIRModel:
    """Deterministic SEIR model integrated with RK4."""

    def __init__(self, config=None):
        self.config = _default_config()
        if config:
            self.config.update(config)
        raise_if_errors(validate_seir_parameters(self.config), "SEIR")
        c = self.config
        self.N = float(c["N"])
        self.beta = float(c["beta"])
        self.sigma = float(c["sigma"])
        self.gamma = float(c["gamma"])
        self.r = float(c["r"])
        self.S0 = float(c["S0"])
        self.E0 = float(c["E0"])
        self.I0 = float(c["I0"])
        self.R0_init = float(c["R0"])
        self.days = int(c["days"])
        self.dt = float(c["dt"])
        self.result = None

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays "S", "E", "I", "R", "time" (one value per day)
        and "R0_basic" (float).
        """
        raise_if_errors(validate_seir_parameters(self.config), "SEIR")
        contact = self.beta * self.r

        def rhs(y):
            s, e, i, _ = y
            force = contact * s * i / self.N
            return np.array([-force,
                             force - self.sigma * e,
                             self.sigma * e - self.gamma * i,
                             self.gamma * i])

        traj = rk4_integrate(rhs, [self.S0, self.E0, self.I0, self.R0_init],
                             self.days, self.dt)
        self.result = {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": basic_reproduction(self.beta, self.r, self.gamma),
        }
        return self.result
