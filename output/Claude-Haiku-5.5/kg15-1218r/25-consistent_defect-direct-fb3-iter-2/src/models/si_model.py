"""Susceptible-Infectious (SI) model."""

import numpy as np

from models.base import (
    check_non_negative,
    check_population,
    check_time_parameters,
    derive_susceptible,
    merge_config,
    raise_if_errors,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1,
}


def validate_si_config(cfg):
    """Return a list of human-readable parameter error messages (empty if valid)."""
    errors = []
    check_non_negative("beta", cfg["beta"], errors)
    check_non_negative("r", cfg["r"], errors)
    check_population(cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"]}, errors)
    check_time_parameters(cfg["days"], cfg["dt"], errors)
    return errors


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N."""

    def __init__(self, config=None):
        user = config if config is not None else {}
        cfg = merge_config(DEFAULT_CONFIG, user)
        cfg = derive_susceptible(cfg, user, ["I0"])
        raise_if_errors(validate_si_config(cfg), "SI")
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.days = int(cfg["days"])
        self.dt = cfg["dt"]

    def run_simulation(self):
        """Integrate the model and return arrays sampled once per day (day 0 .. days)."""
        population = self.N
        rate = self.beta * self.r

        def deriv(y):
            s, i = y
            flow = rate * s * i / population
            return np.array([-flow, flow])

        traj = rk4_integrate(deriv, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0],
            "I": traj[:, 1],
        }
