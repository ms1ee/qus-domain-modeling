"""Standard SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model."""

import numpy as np

from ._common import (
    build_config,
    integrate_daily,
    require_integer,
    require_number,
    require_split,
    safe_inverse,
    steps_per_day,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "contact_rate": 20.0,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 1.0,
    "infectious_in_latent_period": False,
    "latent_infectiousness": 0.5,
}


def seir_rhs(population, beta, contact_rate, sigma, gamma,
             latent_infectious=False, latent_infectiousness=0.5):
    """Return dy/dt for y = [S, E, I, R].

    When ``latent_infectious`` is True, exposed individuals contribute
    ``latent_infectiousness`` times an infectious individual to the force
    of infection.
    """

    def rhs(y):
        s, e, i, _ = y
        pressure = i
        if latent_infectious:
            pressure = i + latent_infectiousness * e
        force = beta * contact_rate * s * pressure / population
        return np.array([-force, force - sigma * e, sigma * e - gamma * i, gamma * i])

    return rhs


def seir_basic_reproduction_number(beta, contact_rate, sigma, gamma,
                                   latent_infectious=False, latent_infectiousness=0.5):
    """Basic reproduction number beta*r*(1/gamma [+ k/sigma if E is infectious])."""
    k = beta * contact_rate
    if k == 0:
        return 0.0
    r0 = k * safe_inverse(gamma)
    if latent_infectious:
        r0 += k * latent_infectiousness * safe_inverse(sigma)
    return r0


class SEIRModel:
    """SEIR model with contact-based transmission and optional latent infectiousness."""

    def __init__(self, config=None):
        cfg = build_config(DEFAULT_CONFIG, config)
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.sigma = cfg["sigma"]
        self.gamma = cfg["gamma"]
        self.contact_rate = cfg["contact_rate"]
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.infectious_in_latent_period = cfg["infectious_in_latent_period"]
        self.latent_infectiousness = cfg["latent_infectiousness"]
        self._validate()

    def _validate(self):
        """Check parameter validity and convert values to numeric types."""
        self.N = require_number("N", self.N, 0, strict=True)
        self.beta = require_number("beta", self.beta, 0)
        self.sigma = require_number("sigma", self.sigma, 0)
        self.gamma = require_number("gamma", self.gamma, 0)
        self.contact_rate = require_number("contact_rate", self.contact_rate, 0)
        self.latent_infectiousness = require_number(
            "latent_infectiousness", self.latent_infectiousness, 0)
        if self.latent_infectiousness > 1:
            raise ValueError("latent_infectiousness must be in [0, 1]")
        self.infectious_in_latent_period = bool(self.infectious_in_latent_period)
        self.S0 = require_number("S0", self.S0, 0)
        self.E0 = require_number("E0", self.E0, 0)
        self.I0 = require_number("I0", self.I0, 0)
        self.R0 = require_number("R0", self.R0, 0)
        self.days = require_integer("days", self.days, 1)
        steps_per_day(self.dt)
        self.dt = require_number("dt", self.dt, 0, strict=True)
        require_split(self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0})

    def basic_reproduction_number(self):
        """Return the basic reproduction number of the current parameters."""
        return seir_basic_reproduction_number(
            self.beta, self.contact_rate, self.sigma, self.gamma,
            self.infectious_in_latent_period, self.latent_infectiousness)

    def run_simulation(self):
        """Integrate the model; returns S, E, I, R, time and R0_basic."""
        self._validate()
        rhs = seir_rhs(self.N, self.beta, self.contact_rate, self.sigma, self.gamma,
                       self.infectious_in_latent_period, self.latent_infectiousness)
        traj = integrate_daily(rhs, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "R0_basic": float(self.basic_reproduction_number()),
        }
