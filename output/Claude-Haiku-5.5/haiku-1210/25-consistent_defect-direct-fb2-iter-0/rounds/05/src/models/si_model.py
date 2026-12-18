"""Susceptible-Infectious (SI) model.

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from models.integrator import rk4_integrate
from models.validation import (
    check_initial,
    check_population,
    check_rate,
    check_time,
    check_totals,
    raise_if_errors,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


def validate_si_parameters(config):
    """Return a list of human readable parameter errors (empty if valid)."""
    errors = []
    n_ok = check_population(config["N"], errors)
    check_rate("beta", config["beta"], errors)
    check_rate("r", config["r"], errors)
    init_ok = all([
        check_initial("S0", config["S0"], errors),
        check_initial("I0", config["I0"], errors),
    ])
    check_time(config["days"], config["dt"], errors)
    if n_ok and init_ok:
        check_totals(config["N"], {"S0": config["S0"], "I0": config["I0"]}, errors)
    return errors


class SIModel:
    """Deterministic SI model integrated with RK4."""

    def __init__(self, config=None):
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        raise_if_errors(validate_si_parameters(self.config), "SI")
        c = self.config
        self.N = float(c["N"])
        self.beta = float(c["beta"])
        self.r = float(c["r"])
        self.S0 = float(c["S0"])
        self.I0 = float(c["I0"])
        self.days = int(c["days"])
        self.dt = float(c["dt"])
        self.result = None

    def run_simulation(self):
        """Run the simulation; returns {"S": array, "I": array}, one value per day."""
        raise_if_errors(validate_si_parameters(self.config), "SI")
        k = self.beta * self.r

        def rhs(y):
            s, i = y
            new_infections = k * s * i / self.N
            return np.array([-new_infections, new_infections])

        traj = rk4_integrate(rhs, [self.S0, self.I0], self.days, self.dt)
        self.result = {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
        return self.result
