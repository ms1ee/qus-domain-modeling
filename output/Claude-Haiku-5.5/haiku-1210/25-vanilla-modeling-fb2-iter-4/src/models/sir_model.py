"""Susceptible-Infectious-Recovered (SIR) model."""

import numpy as np

from numerics import integrate_daily
from validation import ParameterValidator, build_config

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


class SIRModel:
    """SIR model with transmission rate beta and recovery rate gamma.

    The initial recovered count is given by config key 'R0'; the basic
    reproduction number is R0 = beta/gamma (attribute basic_reproduction_number).
    """

    def __init__(self, config=None):
        cfg = build_config(DEFAULT_CONFIG, config, compartments=("I0", "R0"))
        # Raises ValueError with specific messages for invalid input (including gamma = 0).
        ParameterValidator().validate(
            cfg,
            rate_keys=("beta", "gamma"),
            positive_keys=("gamma",),
            initial_keys=("S0", "I0", "R0"),
        )
        self.name = "SIR"
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = int(cfg["S0"])
        self.I0 = int(cfg["I0"])
        self.R0 = int(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.simulation_days = self.days
        # gamma has been validated to be > 0, so this division is safe.
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivatives(self, y):
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Integrate the model; return daily arrays under keys 'S', 'I' and 'R'."""
        traj = integrate_daily(
            self._derivatives, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy(), "R": traj[:, 2].copy()}
