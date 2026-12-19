"""SIR (Susceptible-Infectious-Recovered) model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
"""

import numpy as np

from config import get_model_config
from models.integrators import rk4_integrate, to_result
from validation import (
    check_population_sum,
    check_result_arrays,
    require_days,
    require_finite,
    require_non_negative,
    require_positive,
    require_time_step,
)


class SIRModel:
    """Deterministic SIR model.

    Attribute ``R0`` holds the initial recovered count from the configuration;
    the basic reproduction number is available as ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        cfg = get_model_config("sir", config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.gamma = require_finite("gamma", cfg["gamma"])
        if self.gamma <= 0:
            raise ValueError(
                f"recovery rate gamma must be positive (got {self.gamma}); "
                "R0 = beta/gamma is undefined"
            )
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        s0 = cfg.get("S0")
        if s0 is None:
            self.S0 = self.N - self.I0 - self.R0
        else:
            self.S0 = require_non_negative("S0", s0)
        check_population_sum(self.N, {"S": self.S0, "I": self.I0, "R": self.R0})
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma

    def compute_r0(self):
        """Return the basic reproduction number R0 = beta / gamma."""
        return self.basic_reproduction_number

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays "S", "I", "R" and "time" (length days + 1).
        """
        N, beta, gamma = self.N, self.beta, self.gamma

        def deriv(y):
            s, i, _ = y
            new_infections = beta * s * i / N
            return np.array([-new_infections, new_infections - gamma * i, gamma * i])

        out = rk4_integrate(deriv, [self.S0, self.I0, self.R0], self.days, self.dt)
        result = to_result(out, ["S", "I", "R"])
        check_result_arrays(result, ("S", "I", "R"), N)
        return result
