"""SIR (Susceptible-Infectious-Recovered) epidemic model."""

import numpy as np

from models.base_model import Model
from models.numerics import check_number, check_time_settings, rk4_integrate

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,  # initial number of recovered individuals
    "days": 100,
    "dt": 0.1,
}


class SIRModel(Model):
    """SIR model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

    The basic reproduction number is R0 = beta / gamma.
    Invalid parameters (negative beta, non-positive gamma, inconsistent
    initial conditions) raise ValueError with a descriptive message.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = check_number("beta (transmission rate)", cfg["beta"], minimum=0)
        self.gamma = check_number("gamma (recovery rate)", cfg["gamma"], minimum=0, strict=True)
        self.S0 = check_number("S0", cfg["S0"], minimum=0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        self.R0 = check_number("R0 (initial recovered)", cfg["R0"], minimum=0)
        if self.S0 + self.I0 + self.R0 > self.N * (1.0 + 1e-9):
            raise ValueError(
                f"initial S0 + I0 + R0 ({self.S0 + self.I0 + self.R0}) exceeds N ({self.N})")
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma
        super().__init__("SIR", self.N, self.days)

    def _derivative(self, y):
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Integrate the model; returns {"S", "I", "R"} arrays with one value per day."""
        traj = rk4_integrate(self._derivative, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]}
