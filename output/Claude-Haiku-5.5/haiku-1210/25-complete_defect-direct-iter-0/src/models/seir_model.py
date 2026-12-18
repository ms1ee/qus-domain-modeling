"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model."""

import numpy as np

from models.base import (check_days, check_dt, check_number,
                         check_population, integrate_daily, merge_config)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,   # None -> N - E0 - I0 - R0 (= N - 1 with the defaults)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_infectivity": 0.0,  # relative infectiousness of exposed individuals
}


class SEIRModel:
    """Deterministic SEIR model.

    dS/dt = -beta * S * (I + k*E) / N
    dE/dt =  beta * S * (I + k*E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

    ``k`` is the ``latent_infectivity``; k = 0 reproduces the standard model.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.sigma = check_number("sigma", cfg["sigma"], minimum=0, strict=True)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0, strict=True)
        self.latent_infectivity = check_number(
            "latent_infectivity", cfg["latent_infectivity"], minimum=0)
        self.E0 = check_number("E0", cfg["E0"], minimum=0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        self.R_init = check_number("R0", cfg["R0"], minimum=0)
        if cfg["S0"] is None:
            s0 = self.N - self.E0 - self.I0 - self.R_init
        else:
            s0 = cfg["S0"]
        self.S0 = check_number("S0", s0, minimum=0)
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        check_population(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R_init},
            exact=False,
        )
        self.S = self.E = self.I = self.R = None

    def _rhs(self, y):
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        infection = self.beta * s * (i + self.latent_infectivity * e) / self.N
        incubation = self.sigma * e
        recovery = self.gamma * i
        return np.array([-infection, infection - incubation,
                         incubation - recovery, recovery])

    def run_simulation(self):
        """Run the simulation; returns S, E, I, R, time and R0_basic."""
        y0 = [self.S0, self.E0, self.I0, self.R_init]
        traj = integrate_daily(self._rhs, y0, self.days, self.dt)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.R = traj[:, 3].copy()
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": self.S,
            "E": self.E,
            "I": self.I,
            "R": self.R,
            "R0_basic": self.beta / self.gamma,
        }
