"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Frequency-dependent form for population N:
    dS/dt = -beta * S * (I + eps * E) / N
    dE/dt =  beta * S * (I + eps * E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
eps (config key latent_infectivity, default 0) is the relative infectiousness
during the incubation (exposed) period. eps = 0 is the standard SEIR model.
"""

import numpy as np

from models.numerics import (check_population, merge_config, rk4_daily,
                             steps_per_day, validate_days, validate_non_negative,
                             validate_positive)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,          # None -> N - E0 - I0 - R0 (equals N - 1 for PRD values)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_infectivity": 0.0,
}


class SEIRModel:
    """SEIR epidemic model with optional infectiousness during incubation."""

    def __init__(self, config=None):
        """Create the model. config=None uses the PRD parameters.

        Keys: N, beta, sigma, gamma, S0, E0, I0, R0, days, dt, latent_infectivity.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        if cfg["S0"] is None:
            cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
        self.config = cfg
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.sigma = cfg["sigma"]
        self.gamma = cfg["gamma"]
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.latent_infectivity = cfg["latent_infectivity"]
        self._validate()

    def _validate(self):
        """Parameter validity checks; raises ValueError on invalid input."""
        validate_positive("N", self.N)
        validate_non_negative("beta", self.beta)
        validate_positive("sigma", self.sigma)
        validate_positive("gamma", self.gamma)
        for name in ("S0", "E0", "I0", "R0", "latent_infectivity"):
            validate_non_negative(name, getattr(self, name))
        check_population(self.S0 + self.E0 + self.I0 + self.R0,
                         self.N, "S0 + E0 + I0 + R0")
        self.days = validate_days(self.days)
        steps_per_day(self.dt)

    @property
    def R0_basic(self):
        """Basic reproduction number as specified by the PRD: beta / gamma."""
        return self.beta / self.gamma

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with numpy arrays "S", "E", "I", "R", "time" (day index,
        length days + 1) and the float "R0_basic".
        """

        def rhs(y):
            s_val, e_val, i_val, _ = y
            force = self.beta * s_val * (i_val + self.latent_infectivity * e_val) / self.N
            return np.array([-force,
                             force - self.sigma * e_val,
                             self.sigma * e_val - self.gamma * i_val,
                             self.gamma * i_val])

        out = rk4_daily(rhs, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt)
        return {
            "S": out[:, 0].copy(),
            "E": out[:, 1].copy(),
            "I": out[:, 2].copy(),
            "R": out[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.R0_basic),
        }
