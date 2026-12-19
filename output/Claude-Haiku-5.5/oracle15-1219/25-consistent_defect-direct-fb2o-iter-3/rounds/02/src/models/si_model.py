"""Susceptible-Infectious (SI) model with contact-based transmission.

Equations: dS/dt = -beta*r*S*I/N,  dI/dt = beta*r*S*I/N.
"""

import numpy as np

from models.common import (check_initial_conditions, check_number, check_positive,
                           check_time, raise_if_errors, rk4_integrate)

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 1.0,
}


def collect_si_errors(cfg):
    """Return a list of human-readable parameter errors for the SI model."""
    errors = []
    check_positive(errors, "N", cfg["N"])
    check_number(errors, "beta", cfg["beta"], minimum=0.0, maximum=10.0)
    check_number(errors, "r", cfg["r"], minimum=0.0)
    check_initial_conditions(errors, cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"]})
    check_time(errors, cfg["days"], cfg["dt"])
    return errors


class SIModel:
    """Deterministic SI model integrated with RK4 and sampled daily."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        raise_if_errors(collect_si_errors(cfg))
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])

    def _rhs(self, y):
        """Right-hand side of the SI equations."""
        S, I = y
        new_infections = self.beta * self.r * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation and return daily arrays under keys "S" and "I"."""
        traj = rk4_integrate(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0], "I": traj[:, 1]}
