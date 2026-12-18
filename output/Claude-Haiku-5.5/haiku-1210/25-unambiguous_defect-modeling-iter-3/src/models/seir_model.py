"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model.

    force of infection  lambda = beta * r * S * (I + eps * E) / N
    dS/dt = -lambda
    dE/dt =  lambda - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

eps = latent infectiousness factor (0 when exposed individuals are not infectious).
"""

import numpy as np

from ._ode_utils import integrate_ode, validate_time_settings

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "r": 20.0,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,               # None -> N - E0 - I0 - R0
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 1.0,
    "latent_infectious": False,
    "latent_infectiousness": 0.5,
}


class SEIRModel:
    """SEIR model with optional infectiousness during the latent period."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.name = "SEIR"
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])
        self.S0 = ((self.N - self.E0 - self.I0 - self.R0) if cfg["S0"] is None
                   else float(cfg["S0"]))
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.time_step = self.dt
        self.includes_latent_infectiousness = bool(cfg["latent_infectious"])
        self.latent_infectiousness = float(cfg["latent_infectiousness"])
        self._validate()

    def _validate(self):
        """Reject invalid rates, negative states and states that do not sum to N."""
        if self.N <= 0:
            raise ValueError("total population N must be positive")
        if self.beta < 0 or self.r < 0:
            raise ValueError("beta and r must be non-negative")
        if self.sigma <= 0:
            raise ValueError("incubation-to-infection rate sigma must be positive")
        if self.gamma <= 0:
            raise ValueError("recovery rate gamma must be positive")
        if not 0.0 <= self.latent_infectiousness <= 1.0:
            raise ValueError("latent infectiousness must lie in [0, 1]")
        states = (self.S0, self.E0, self.I0, self.R0)
        if any(value < 0 for value in states):
            raise ValueError("initial states must be non-negative")
        if abs(sum(states) - self.N) > 1e-6 * self.N:
            raise ValueError("S0 + E0 + I0 + R0 must equal N")
        validate_time_settings(self.days, self.dt)

    def basic_reproduction(self):
        """Basic reproduction number beta*r*(eps/sigma + 1/gamma)."""
        eps = self.latent_infectiousness if self.includes_latent_infectiousness else 0.0
        return self.beta * self.r * (eps / self.sigma + 1.0 / self.gamma)

    def run_simulation(self):
        """Integrate SEIR and return S, E, I, R, time and R0_basic."""
        n = self.N
        rate = self.beta * self.r
        sigma, gamma = self.sigma, self.gamma
        eps = self.latent_infectiousness if self.includes_latent_infectiousness else 0.0

        def rhs(_t, y):
            s, e, i, _r = np.maximum(y, 0.0)
            force = rate * s * (i + eps * e) / n
            return [-force, force - sigma * e, sigma * e - gamma * i, gamma * i]

        y = integrate_ode(rhs, [self.S0, self.E0, self.I0, self.R0], self.days, self.time_step)
        return {
            "S": np.clip(y[0], 0.0, None),
            "E": np.clip(y[1], 0.0, None),
            "I": np.clip(y[2], 0.0, None),
            "R": np.clip(y[3], 0.0, None),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction()),
        }
