"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model.

Equations (contact-based force of infection):
    lambda = beta * r * (I + eps * E) / N
    dS/dt = -lambda * S
    dE/dt =  lambda * S - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
eps (latent_infectiousness) is 0 for the standard model, i.e. exposed
individuals are not infectious. The basic reproduction number is
R0 = beta * r / gamma.
"""

import math

import numpy as np

from numerics import integrate_rk4
from validation import (
    check_population,
    check_rate,
    check_time,
    is_finite_number,
    raise_on_errors,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,  # None -> N - E0 - I0 - R0 (i.e. N - 1 with the defaults)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model returning daily S, E, I, R arrays and the basic reproduction number."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        if cfg["S0"] is None and all(
            is_finite_number(cfg[k]) for k in ("N", "E0", "I0", "R0")
        ):
            cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
        self.config = cfg
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.sigma = cfg["sigma"]
        self.gamma = cfg["gamma"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.latent_infectiousness = cfg["latent_infectiousness"]
        self.validate_parameters()

    def validate_parameters(self):
        """Raise ValueError listing every invalid parameter."""
        errors = []
        errors += check_population(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0},
        )
        errors += check_rate("transmission rate beta", self.beta)
        errors += check_rate("incubation-to-infection rate sigma", self.sigma)
        errors += check_rate("recovery rate gamma", self.gamma)
        errors += check_rate("contact rate r", self.r)
        errors += check_rate("latent infectiousness", self.latent_infectiousness, upper=1.0)
        errors += check_time(self.days, self.dt)
        raise_on_errors("SEIR", errors)

    def basic_reproduction_number(self):
        """Return R0 = beta * r / gamma (infinite if gamma = 0)."""
        if self.gamma == 0:
            return math.inf
        return self.beta * self.r / self.gamma

    def run_simulation(self):
        """Return {"S","E","I","R","time","R0_basic"} for day 0 .. days."""
        self.validate_parameters()
        eps = self.latent_infectiousness

        def derivative(y):
            s, e, i, _ = y
            force = self.beta * self.r * (i + eps * e) / self.N
            new_exposed = force * s
            progression = self.sigma * e
            recoveries = self.gamma * i
            return np.array([-new_exposed, new_exposed - progression,
                             progression - recoveries, recoveries])

        traj = integrate_rk4(
            derivative, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": np.arange(traj.shape[0]),
            "R0_basic": float(self.basic_reproduction_number()),
        }
