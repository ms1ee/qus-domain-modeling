"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations:
    force = beta * r * S * (I + f * E) / N     with f = latent factor if the
                                               latent period is infectious, else 0
    dS/dt = -force
    dE/dt =  force - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

Basic reproduction number: R0 = beta * r / gamma.
"""

import numpy as np

from models._numerics import (
    check_number,
    check_positive_int,
    check_time_step,
    integrate_rk4,
    merge_config,
)

DAYS_PER_MONTH = 30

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
    "months": 6,
    "days": None,
    "dt": 0.1,
    "latent_infectiousness": False,
    "latent_infectiousness_factor": 0.5,
}


class SEIRModel:
    """SEIR model with an optional infectious incubation (latent) period."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_positive_int("N", cfg["N"])
        self.beta = check_number("beta", cfg["beta"], minimum=0.0)
        self.sigma = check_number("sigma", cfg["sigma"], minimum=0.0)
        self.gamma = check_number("gamma", cfg["gamma"])
        if self.gamma <= 0:
            raise ValueError("recovery rate gamma must be positive")
        self.r = check_number("r", cfg["r"], minimum=0.0)
        self.E0 = check_number("E0", cfg["E0"], minimum=0.0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0.0)
        self.R0_init = check_number("R0", cfg["R0"], minimum=0.0)
        s0 = cfg["S0"]
        if s0 is None:
            s0 = self.N - self.E0 - self.I0 - self.R0_init
        self.S0 = check_number("S0", s0, minimum=0.0)
        if self.S0 + self.E0 + self.I0 + self.R0_init > self.N + 1e-9:
            raise ValueError("initial compartments must not exceed N")
        self.simulation_months = check_positive_int("months", cfg["months"])
        days = cfg["days"]
        if days is None:
            days = self.simulation_months * DAYS_PER_MONTH
        self.days = check_positive_int("days", days)
        self.dt = check_time_step(cfg["dt"])
        self.latent_infectiousness = bool(cfg["latent_infectiousness"])
        self.latent_infectiousness_factor = check_number(
            "latent_infectiousness_factor", cfg["latent_infectiousness_factor"], minimum=0.0
        )
        self.R0_basic = self.beta * self.r / self.gamma

    def _rhs(self, y):
        """Right-hand side of the SEIR system for state y = [S, E, I, R]."""
        s, e, i, _ = y
        infectious = i
        if self.latent_infectiousness:
            infectious = i + self.latent_infectiousness_factor * e
        force = self.beta * self.r * s * infectious / self.N
        return np.array([
            -force,
            force - self.sigma * e,
            self.sigma * e - self.gamma * i,
            self.gamma * i,
        ])

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with keys "S", "E", "I", "R", "time" (numpy arrays with one
        value per day, day 0 .. days) and "R0_basic" (float).
        """
        y0 = [self.S0, self.E0, self.I0, self.R0_init]
        traj = integrate_rk4(self._rhs, y0, self.days, self.dt)
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.R0_basic),
        }
