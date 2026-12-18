"""SIR (Susceptible-Infectious-Recovered) epidemic model with parameter validation."""

import numpy as np

from .common import (
    integrate_rk4,
    require_non_negative,
    require_number,
    require_positive,
    validate_initial_conditions,
    validate_population,
    validate_time,
)

DEFAULT_CONFIG = {"N": 10000, "beta": 0.05, "gamma": 0.1, "I0": 1, "R0": 0, "days": 100, "dt": 1}


class SIRModel:
    """SIR model: dS = -beta*S*I/N, dI = beta*S*I/N - gamma*I, dR = gamma*I.

    Config keys: N, beta, gamma, S0, I0, R0 (initial recovered count), days, dt.
    If S0 is omitted it is N - I0 - R0.
    """

    def __init__(self, config=None):
        user_config = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_config)
        if "S0" not in user_config:
            cfg["S0"] = (
                validate_population(cfg["N"])
                - require_number("I0", cfg["I0"])
                - require_number("R0", cfg["R0"])
            )
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.gamma = cfg["gamma"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]  # initial number of recovered individuals
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.validate()

    def validate(self):
        """Detect parameter anomalies and raise ValueError with a specific message."""
        self.N = validate_population(self.N)
        self.beta = require_non_negative("beta", self.beta)
        if require_number("gamma", self.gamma) == 0:
            raise ValueError(
                "gamma=0: the recovery rate must be positive; with gamma=0 the basic "
                "reproduction number R0=beta/gamma is undefined"
            )
        self.gamma = require_positive("gamma", self.gamma)
        validate_initial_conditions(
            self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0}
        )
        self.days, self.dt = validate_time(self.days, self.dt)

    def basic_reproduction_number(self):
        """Return the basic reproduction number R0 = beta / gamma."""
        self.validate()
        return self.beta / self.gamma

    def run_simulation(self):
        """Integrate the SIR model.

        Returns
        -------
        dict with keys "S", "I", "R": arrays with one value per day (day 0 .. days).
        """
        self.validate()
        population, beta, gamma = self.N, self.beta, self.gamma

        def deriv(y):
            s, i, _r = y
            new_infections = beta * s * i / population
            return np.array([-new_infections, new_infections - gamma * i, gamma * i])

        trajectory = integrate_rk4(
            deriv, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
