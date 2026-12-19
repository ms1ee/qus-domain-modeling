"""SI (Susceptible-Infectious) model with logistic-type dynamics.

Equations:
    dS/dt = -(beta * r / N) * S * I
    dI/dt = +(beta * r / N) * S * I
"""

from config import get_model_config
from models.integrators import rk4_integrate, to_result
from validation import (
    check_population_sum,
    check_result_arrays,
    require_days,
    require_non_negative,
    require_positive,
    require_time_step,
)


class SIModel:
    """Deterministic SI model simulated with a fixed-step RK4 integrator."""

    def __init__(self, config=None):
        cfg = get_model_config("si", config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        s0 = cfg.get("S0")
        self.S0 = self.N - self.I0 if s0 is None else require_non_negative("S0", s0)
        check_population_sum(self.N, {"S": self.S0, "I": self.I0})
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays "S", "I" and "time" (length days + 1).
        """
        k = self.beta * self.r / self.N

        def deriv(y):
            s, i = y
            new_infections = k * s * i
            return [-new_infections, new_infections]

        out = rk4_integrate(deriv, [self.S0, self.I0], self.days, self.dt)
        result = to_result(out, ["S", "I"])
        check_result_arrays(result, ("S", "I"), self.N)
        return result
