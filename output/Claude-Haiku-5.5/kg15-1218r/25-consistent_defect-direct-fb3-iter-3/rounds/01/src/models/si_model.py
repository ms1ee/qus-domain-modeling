"""Classic SI (Susceptible-Infectious) model.

Force of infection: beta * r * S * I / N, with contact rate r.
"""

import numpy as np

from models.utils import (default_susceptible, merge_config, raise_on_errors,
                          rk4_integrate, validate_initial_conditions,
                          validate_population, validate_rates,
                          validate_time_parameters)

DEFAULT_CONFIG = {"N": 10000, "beta": 0.01, "r": 10, "I0": 1, "days": 200, "dt": 1.0}


class SIModel:
    """Susceptible-Infectious model with a deterministic ODE solver."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        explicit_s0 = config is not None and "S0" in config
        if not explicit_s0:
            cfg["S0"] = default_susceptible(cfg["N"], [cfg["I0"]])
        self.config = cfg
        for key, value in cfg.items():
            setattr(self, key, value)
        self._validate()

    def _validate(self):
        """Raise ValueError if any parameter is invalid."""
        errors = []
        errors += validate_population(self.N)
        errors += validate_rates({"beta": self.beta, "r": self.r})
        errors += validate_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0})
        errors += validate_time_parameters(self.days, self.dt)
        raise_on_errors(errors)

    def run_simulation(self):
        """Return {"S": array, "I": array}, one value per day from day 0 to ``days``."""
        self._validate()
        contact = float(self.beta) * float(self.r)
        N = float(self.N)

        def deriv(y):
            S, I = y
            new_infections = contact * S * I / N
            return np.array([-new_infections, new_infections])

        traj = rk4_integrate(deriv, [self.S0, self.I0], int(self.days), float(self.dt))
        return {"S": traj[:, 0], "I": traj[:, 1]}
