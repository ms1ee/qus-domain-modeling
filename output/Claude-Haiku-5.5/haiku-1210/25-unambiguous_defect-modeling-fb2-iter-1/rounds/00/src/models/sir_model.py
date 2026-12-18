"""SIR (Susceptible-Infectious-Recovered) model with parameter validation."""

import numpy as np

from models.numerics import (
    integrate_euler,
    require_non_negative,
    require_positive_finite,
    require_positive_int,
    steps_per_day,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR model: dS/dt = -beta*S*I/N, dI/dt = beta*S*I/N - gamma*I, dR/dt = gamma*I.

    ``R0`` in the configuration is the initial number of recovered individuals.
    The basic reproduction number is available as ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.N = require_positive_finite("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        # A zero recovery rate makes R0 = beta/gamma undefined, so it is rejected.
        self.gamma = require_positive_finite("gamma", cfg["gamma"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = self.N - self.I0 - self.R0
        else:
            self.S0 = require_non_negative("S0", cfg["S0"])
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive_finite("dt", cfg["dt"])
        steps_per_day(self.dt)
        total = self.S0 + self.I0 + self.R0
        if total > self.N * (1.0 + 1e-9):
            raise ValueError(
                f"S0 + I0 + R0 ({total}) must not exceed N ({self.N})"
            )

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def run_simulation(self):
        """Integrate the model.

        Returns a dict with keys "S", "I" and "R": numpy arrays with one value
        per day from day 0 to day ``days``.
        """
        k = self.beta / self.N

        def rhs(state):
            s, i, _r = state
            infection = k * s * i
            return np.array([-infection, infection - self.gamma * i, self.gamma * i])

        trajectory = integrate_euler(
            rhs, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
