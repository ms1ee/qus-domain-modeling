"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

The force of infection is beta*r*S*(I + eps*E)/N, where eps is the relative
infectiousness of exposed (latent) individuals.  eps = 0 reproduces the standard
model in which latent individuals are not infectious.
"""

import numpy as np

from models.base_model import Model, default_susceptible, merge_config, rk4_integrate
from models.validation import (
    check_initial_conditions,
    check_population,
    check_rate,
    check_time_parameters,
    raise_on_errors,
)


class SEIRModel(Model):
    """SEIR model with contact rate r and incubation-to-infection rate sigma."""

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
        "days": 160,
        "dt": 1.0,
        "latent_infectiousness": 0.0,
    }

    def __init__(self, config=None):
        cfg = merge_config(self.DEFAULT_CONFIG, config)
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.sigma = cfg["sigma"]
        self.gamma = cfg["gamma"]
        self.r = cfg["r"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.latent_infectiousness = cfg["latent_infectiousness"]
        if cfg["S0"] is not None:
            self.S0 = cfg["S0"]
        else:
            self.S0 = default_susceptible(self.N, self.E0, self.I0, self.R0)
        super().__init__("SEIR", self.N, self.days, self.dt)
        self.validate_parameters()
        self.basic_reproduction_number = self.beta * self.r / self.gamma

    def validate_parameters(self):
        """Raise ValueError describing every invalid parameter."""
        errors = []
        errors += check_population(self.N)
        errors += check_time_parameters(self.days, self.dt)
        errors += check_rate("beta", self.beta)
        errors += check_rate("sigma", self.sigma)
        errors += check_rate(
            "gamma",
            self.gamma,
            positive=True,
            hint="basic reproduction number R0 = beta*r/gamma would divide by zero",
        )
        errors += check_rate("r", self.r)
        errors += check_rate("latent_infectiousness", self.latent_infectiousness)
        errors += check_initial_conditions(
            self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0}
        )
        raise_on_errors(errors)

    def _derivatives(self, y):
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        force = self.beta * self.r * s * (i + self.latent_infectiousness * e) / self.N
        new_exposed = force
        progression = self.sigma * e
        recoveries = self.gamma * i
        return np.array([-force, new_exposed - progression, progression - recoveries, recoveries])

    def run_simulation(self):
        """Simulate the model; returns S, E, I, R, time and the basic reproduction number."""
        self.validate_parameters()
        traj = rk4_integrate(
            self._derivatives, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(int(self.days) + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
