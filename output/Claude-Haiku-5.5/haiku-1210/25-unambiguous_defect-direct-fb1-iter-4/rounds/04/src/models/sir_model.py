"""Susceptible-Infectious-Recovered (SIR) model.

Dynamics (beta: transmission rate, gamma: recovery rate)::

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma, which requires a
strictly positive recovery rate.
"""

import numpy as np

from models.ode_utils import (check_nonnegative, check_positive,
                              check_population_split, check_time_settings,
                              integrate_ode)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """Deterministic SIR model.

    Config key ``R0`` is the initial number of recovered individuals; the basic
    reproduction number is available through :meth:`basic_reproduction_number`.
    Invalid parameters (negative transmission rate, non-positive recovery rate)
    raise ValueError with a descriptive message.
    """

    def __init__(self, config=None):
        user_config = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_config)

        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        # R0 = beta / gamma is undefined for a zero recovery rate, so gamma must be > 0.
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.initial_recovered = check_nonnegative("R0", cfg["R0"])
        default_s0 = self.N - self.I0 - self.initial_recovered
        self.S0 = check_nonnegative("S0", user_config.get("S0", default_s0))
        check_population_split(self.N, S=self.S0, I=self.I0,
                               R=self.initial_recovered)
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])

    def basic_reproduction_number(self):
        """Return R0 = beta / gamma."""
        return self.beta / self.gamma

    def _rhs(self, t, y):
        """Right-hand side of the SIR equations."""
        S, I, _ = y
        new_infections = self.beta * S * I / self.N
        recoveries = self.gamma * I
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays "time", "S", "I", "R" of length days + 1.
        """
        y = integrate_ode(self._rhs,
                          [self.S0, self.I0, self.initial_recovered],
                          self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": np.ascontiguousarray(y[:, 0]),
            "I": np.ascontiguousarray(y[:, 1]),
            "R": np.ascontiguousarray(y[:, 2]),
        }
