"""SI (Susceptible-Infectious) epidemic model."""

import numpy as np

from .common import (
    integrate_rk4,
    require_non_negative,
    require_number,
    validate_initial_conditions,
    validate_population,
    validate_time,
)

DEFAULT_CONFIG = {"N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 1}


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N.

    Config keys: N, beta, r, S0, I0, days, dt. If S0 is omitted it is N - I0.
    """

    def __init__(self, config=None):
        user_config = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_config)
        if "S0" not in user_config:
            cfg["S0"] = validate_population(cfg["N"]) - require_number("I0", cfg["I0"])
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.validate()

    def validate(self):
        """Validate all parameters; raise ValueError with a specific message on error."""
        self.N = validate_population(self.N)
        self.beta = require_non_negative("beta", self.beta)
        self.r = require_non_negative("r", self.r)
        validate_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0})
        self.days, self.dt = validate_time(self.days, self.dt)

    def run_simulation(self):
        """Integrate the SI model.

        Returns
        -------
        dict with keys "S" and "I": arrays with one value per day (day 0 .. days).
        """
        self.validate()
        population, beta, r = self.N, self.beta, self.r

        def deriv(y):
            s, i = y
            new_infections = beta * r * s * i / population
            return np.array([-new_infections, new_infections])

        trajectory = integrate_rk4(deriv, [self.S0, self.I0], self.days, self.dt)
        return {"S": trajectory[:, 0].copy(), "I": trajectory[:, 1].copy()}
