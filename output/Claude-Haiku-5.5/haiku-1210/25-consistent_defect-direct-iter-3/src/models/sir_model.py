"""Susceptible-Infectious-Recovered (SIR) model with parameter validation.

Dynamics (N = total population):
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta / gamma.

Detected anomalies (ValueError with a specific message):
    1. non-numeric / non-finite parameters
    2. negative rates (beta, gamma)
    3. out-of-range rates
    4. abnormal initial conditions (negative compartments or sum != N)
    5. incorrect time parameters (days not a positive integer, dt outside (0, 1])
    6. abnormal population (N <= 0)
Edge case gamma = 0 is valid: there is no recovery and the model reduces to SI.
"""

import numpy as np

from models.integrator import rk4_integrate
from utils import (
    check_conservation,
    check_days,
    check_dt,
    check_non_negative,
    check_population_split,
    check_positive,
    check_range,
    get_logger,
    merge_config,
)

logger = get_logger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}
MAX_RATE = 100.0


class SIRModel:
    """SIR epidemic model. The config key R0 is the initial recovered count."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        if self.N < 1:
            raise ValueError(f"population N must be at least 1, got {self.N}")
        self.beta = check_range("beta", cfg["beta"], 0.0, MAX_RATE)
        self.gamma = check_range("gamma", cfg["gamma"], 0.0, MAX_RATE)
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        check_population_split(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.basic_reproduction_number = self.compute_basic_reproduction_number()
        if self.gamma == 0:
            logger.warning("gamma=0: no recovery, the SIR model reduces to the SI model")

    def compute_basic_reproduction_number(self):
        """Return R0 = beta / gamma, handling gamma = 0 without division by zero."""
        if self.gamma > 0:
            return self.beta / self.gamma
        return float("inf") if self.beta > 0 else 0.0

    def _derivative(self, y):
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation; returns arrays 'S', 'I', 'R' and 'time' (days 0..days)."""
        traj = rk4_integrate(
            self._derivative, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        result = {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
        check_conservation([result["S"], result["I"], result["R"]], self.N, "SIR")
        return result
