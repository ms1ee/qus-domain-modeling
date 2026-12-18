"""SIR (Susceptible-Infectious-Recovered) epidemic model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta / gamma.
"""

import numpy as np

from models.integrator import integrate_rk4
from validators import (
    check_time_step,
    require_non_negative,
    require_positive,
    require_positive_int,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


def _validate_gamma(value):
    """Validate the recovery rate; zero makes R0 = beta / gamma undefined."""
    try:
        return require_positive("gamma", value)
    except ValueError as exc:
        raise ValueError(
            "recovery rate gamma must be positive (R0 = beta/gamma is undefined "
            f"otherwise): {exc}"
        ) from exc


class SIRModel:
    """Deterministic SIR model.

    The config key ``R0`` denotes the initial number of recovered individuals;
    the basic reproduction number is available as ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        cfg = self.config
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.gamma = _validate_gamma(cfg["gamma"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        self.days = require_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        if self.S0 + self.I0 + self.R0 > self.N * (1 + 1e-9):
            raise ValueError("S0 + I0 + R0 must not exceed the total population N")

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def run_simulation(self):
        """Integrate the model and return daily S, I, R trajectories."""
        beta, gamma, population = self.beta, self.gamma, self.N

        def rhs(y):
            new_infections = beta * y[0] * y[1] / population
            recoveries = gamma * y[1]
            return np.array([-new_infections, new_infections - recoveries, recoveries])

        traj = integrate_rk4(rhs, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
            "R0_basic": float(self.basic_reproduction_number),
        }
