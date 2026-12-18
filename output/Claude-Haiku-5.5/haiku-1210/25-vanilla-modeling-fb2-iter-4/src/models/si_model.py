"""Susceptible-Infectious (SI) model."""

import numpy as np

from numerics import integrate_daily
from validation import ParameterValidator, build_config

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
        cfg = build_config(DEFAULT_CONFIG, config, compartments=("I0",))
        ParameterValidator().validate(
            cfg,
            rate_keys=("beta",),
            contact_keys=("r",),
            initial_keys=("S0", "I0"),
        )
        self.name = "SI"
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = int(cfg["S0"])
        self.I0 = int(cfg["I0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.simulation_days = self.days

    def _derivatives(self, y):
        """Right-hand side of the SI equations."""
        s, i = y
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Integrate the model; return daily arrays under keys 'S' and 'I'."""
        traj = integrate_daily(self._derivatives, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
