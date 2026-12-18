"""SI (Susceptible-Infectious) epidemic model."""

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
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N.

    Config keys: N, beta, r, S0, I0, days, dt.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = int(check_positive("N", cfg["N"]))
        self.beta = check_non_negative("beta", cfg["beta"])
        self.r = check_non_negative("r", cfg["r"])
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.days = check_days(cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        if abs(self.S0 + self.I0 - self.N) > 1e-9 * max(1.0, float(self.N)):
            raise ValueError(
                f"S0 + I0 must equal N ({self.S0} + {self.I0} != {self.N})"
            )

    def run_simulation(self) -> dict:
        """Integrate the model.

        Returns:
            dict with numpy arrays "S" and "I", one value per day from day 0 to ``days``.
        """
        n_pop = float(self.N)
        k = self.beta * self.r

        def rhs(y):
            s, i = y
            new = k * s * i / n_pop
            return np.array([-new, new])

        traj = rk4_integrate(rhs, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
