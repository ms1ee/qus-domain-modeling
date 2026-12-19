"""SEIR (Susceptible-Exposed-Infectious-Recovered) model with daily updates.

Daily update (dt = 1 day), force of infection lambda = beta * r * (I + eps * E) / N:
    S[t+1] = S[t] - lambda * S[t]
    E[t+1] = E[t] + lambda * S[t] - sigma * E[t]
    I[t+1] = I[t] + sigma * E[t] - gamma * I[t]
    R[t+1] = R[t] + gamma * I[t]

eps (latent_infectiousness) is 0 for the standard model; a positive value
makes exposed individuals infectious during the incubation period.
"""

import numpy as np

from config import get_model_config
from models.integrators import euler_integrate, to_result
from validation import (
    check_population_sum,
    check_result_arrays,
    require_days,
    require_non_negative,
    require_positive,
    require_time_step,
)


class SEIRModel:
    """Deterministic SEIR model with optional infectiousness during latency."""

    def __init__(self, config=None):
        cfg = get_model_config("seir", config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.r = require_non_negative("r", cfg["r"])
        self.latent_infectiousness = require_non_negative(
            "latent_infectiousness", cfg.get("latent_infectiousness", 0.0)
        )
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        s0 = cfg.get("S0")
        if s0 is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = require_non_negative("S0", s0)
        check_population_sum(
            self.N, {"S": self.S0, "E": self.E0, "I": self.I0, "R": self.R0}
        )
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        self.contact_rate = self.beta * self.r

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number, R0 = beta*r*(eps/sigma + 1/gamma)."""
        return self.contact_rate * (
            self.latent_infectiousness / self.sigma + 1.0 / self.gamma
        )

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays "S", "E", "I", "R", "time" (length days + 1)
        and the float "R0_basic".
        """
        k = self.contact_rate / self.N
        eps = self.latent_infectiousness
        sigma, gamma = self.sigma, self.gamma

        def deriv(y):
            s, e, i, _ = y
            force = k * s * (i + eps * e)
            return np.array([-force, force - sigma * e, sigma * e - gamma * i, gamma * i])

        out = euler_integrate(
            deriv, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        result = to_result(out, ["S", "E", "I", "R"])
        check_result_arrays(result, ("S", "E", "I", "R"), self.N)
        result["R0_basic"] = float(self.basic_reproduction_number)
        return result
