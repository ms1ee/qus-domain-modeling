"""Susceptible-Infectious-Recovered (SIR) model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
The basic reproduction number is R0 = beta / gamma.
"""
import numpy as np

from models.numerics import (check_nonnegative, check_population,
                             check_positive, check_time_settings, euler_daily)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR epidemic model integrated with an explicit Euler scheme.

    The config key ``R0`` is the *initial number of recovered individuals*;
    the basic reproduction number is available as
    :attr:`basic_reproduction_number`.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config is not None:
            cfg.update(dict(config))
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = check_nonnegative("S0", self.N - self.I0 - self.R0)
        else:
            self.S0 = check_nonnegative("S0", cfg["S0"])
        check_population(self.N, {"S0": self.S0, "I0": self.I0,
                                  "R0": self.R0})
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number beta / gamma."""
        return self.beta / self.gamma

    def _rhs(self, state):
        """Right-hand side of the SIR equations."""
        susceptible, infectious, _recovered = state
        new_infections = self.beta * susceptible * infectious / self.N
        recoveries = self.gamma * infectious
        return np.array([-new_infections, new_infections - recoveries,
                         recoveries])

    def run_simulation(self):
        """Run the simulation; returns daily S, I, R, time arrays (day 0..days)."""
        trajectory = euler_daily(self._rhs, [self.S0, self.I0, self.R0],
                                 self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
