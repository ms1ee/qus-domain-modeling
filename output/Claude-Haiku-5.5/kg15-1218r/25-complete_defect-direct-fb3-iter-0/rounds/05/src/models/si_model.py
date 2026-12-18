"""Classic SI (Susceptible-Infectious) model."""

import numpy as np

from models.common import check_population, get_count, get_number, merge_config
from models.integrators import integrate_daily, steps_per_day

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = get_number(cfg, "N", positive=True)
        self.beta = get_number(cfg, "beta")
        self.r = get_number(cfg, "r")
        self.S0 = get_number(cfg, "S0")
        self.I0 = get_number(cfg, "I0")
        self.days = get_count(cfg, "days", minimum=1)
        self.dt = get_number(cfg, "dt", positive=True)
        steps_per_day(self.dt)
        check_population(self.N, {"S": self.S0, "I": self.I0})

    def _rhs(self, y):
        """Right-hand side of the SI equations."""
        s, i = y
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation and return daily S and I arrays (day 0..days)."""
        traj = integrate_daily(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
        }
