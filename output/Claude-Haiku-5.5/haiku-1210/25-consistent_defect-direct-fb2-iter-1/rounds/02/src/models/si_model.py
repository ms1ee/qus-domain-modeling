"""SI (Susceptible-Infectious) model."""

from __future__ import annotations

import numpy as np

from models._integrators import euler_daily
from models._validation import (
    check_initial_conditions,
    check_number,
    check_time_parameters,
    is_real_number,
    raise_if_errors,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


def validate_si_config(cfg: dict) -> list:
    """Return a list of human-readable parameter problems (empty if valid)."""
    errors: list = []
    n_ok = check_number("Population N", cfg["N"], errors, positive=True)
    check_number("Transmission rate beta", cfg["beta"], errors, nonnegative=True)
    check_number("Contact rate r", cfg["r"], errors, nonnegative=True)
    s_ok = check_number("Initial S0", cfg["S0"], errors, nonnegative=True)
    i_ok = check_number("Initial I0", cfg["I0"], errors, nonnegative=True)
    if n_ok and s_ok and i_ok:
        check_initial_conditions({"S0": cfg["S0"], "I0": cfg["I0"]}, cfg["N"], errors)
    check_time_parameters(cfg["days"], cfg["dt"], errors)
    return errors


class SIModel:
    """Susceptible-Infectious model with contact-based transmission.

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        raise_if_errors(validate_si_config(cfg), "SI")
        self.config = cfg
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])

    def run_simulation(self) -> dict:
        """Integrate the model and return daily S and I arrays (day 0 .. days)."""
        raise_if_errors(validate_si_config(self.config), "SI")
        beta_r = self.beta * self.r
        n_pop = self.N

        def deriv(y):
            s, i = y
            new_inf = beta_r * s * i / n_pop
            return np.array([-new_inf, new_inf])

        out = euler_daily(deriv, [self.S0, self.I0], self.days, self.dt)
        return {
            "S": out[:, 0].copy(),
            "I": out[:, 1].copy(),
            "time": np.arange(self.days + 1),
        }
