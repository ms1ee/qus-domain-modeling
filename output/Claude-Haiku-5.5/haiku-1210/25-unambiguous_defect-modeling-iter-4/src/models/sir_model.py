"""SIR (Susceptible-Infectious-Recovered) epidemic model."""

from __future__ import annotations

import numpy as np

from models.common import (
    check_days,
    check_non_negative,
    check_positive,
    merge_config,
    rk4_integrate,
)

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
    """SIR model: dS = -beta*S*I/N, dI = beta*S*I/N - gamma*I, dR = gamma*I.

    Config keys: N, beta, gamma, S0, I0, R0 (initial recovered count), days, dt.
    ``S0`` defaults to N - I0 - R0 when None.

    Attributes:
        basic_reproduction_number: R0 = beta / gamma.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = int(check_positive("N", cfg["N"]))
        self.beta = check_non_negative("beta", cfg["beta"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        if self.gamma == 0:
            raise ValueError(
                "recovery rate gamma must be positive (got 0); R0 = beta/gamma is undefined"
            )
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0 = check_non_negative("R0", cfg["R0"])  # initial recovered count
        if cfg["S0"] is None:
            self.S0 = float(self.N) - self.I0 - self.R0
        else:
            self.S0 = check_non_negative("S0", cfg["S0"])
        if self.S0 < 0:
            raise ValueError("initial susceptible count would be negative")
        if abs(self.S0 + self.I0 + self.R0 - self.N) > 1e-6:
            raise ValueError("S0 + I0 + R0 must equal N")
        self.days = check_days(cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma

    def run_simulation(self) -> dict:
        """Integrate the model.

        Returns:
            dict with numpy arrays "S", "I", "R", one value per day from day 0 to ``days``.
        """
        n_pop = float(self.N)
        beta, gamma = self.beta, self.gamma

        def rhs(y):
            s, i, _ = y
            new = beta * s * i / n_pop
            return np.array([-new, new - gamma * i, gamma * i])

        traj = rk4_integrate(rhs, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy(), "R": traj[:, 2].copy()}
