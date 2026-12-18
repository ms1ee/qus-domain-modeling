"""Susceptible-Infectious-Recovered (SIR) model with parameter validation.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta / gamma.
"""
import numpy as np

from models.integrators import rk4_integrate
from models.validation import (
    as_finite_float,
    check_initial_conditions,
    check_non_negative,
    check_population,
    check_rate,
    check_time_parameters,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,  # initial recovered count (not the reproduction number)
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR epidemic model.

    Detected parameter anomalies (each raises ValueError with a specific message):
        1. negative values (beta, gamma, initial counts)
        2. gamma = 0 (division by zero in R0 = beta / gamma)
        3. abnormal initial conditions (I0 <= 0, or S0 + I0 + R0 > N)
        4. incorrect time parameters (days <= 0 or non-integer, dt outside (0, 1])
        5. abnormal population values (N <= 0, NaN, infinite or non-numeric)
        6. out-of-range or non-numeric rates
    """

    def __init__(self, config=None):
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        self.config = cfg
        self.N = check_population(cfg["N"])
        self.beta = check_rate("transmission rate beta", cfg["beta"])

        gamma_raw = as_finite_float("recovery rate gamma", cfg["gamma"])
        if gamma_raw < 0:
            raise ValueError(
                f"recovery rate gamma must be non-negative, got {gamma_raw}"
            )
        if gamma_raw == 0:
            raise ValueError(
                "recovery rate gamma = 0 is not allowed: the basic reproduction "
                "number R0 = beta/gamma would divide by zero and infected "
                "individuals would never recover"
            )
        self.gamma = check_rate("recovery rate gamma", gamma_raw)

        self.S0 = check_non_negative("initial susceptible S0", cfg["S0"])
        self.I0 = check_non_negative("initial infected I0", cfg["I0"])
        self.R0_init = check_non_negative("initial recovered R0", cfg["R0"])
        if self.I0 <= 0:
            raise ValueError(
                "initial infected count I0 must be positive, otherwise no epidemic occurs"
            )
        check_initial_conditions(
            self.N, S0=self.S0, I0=self.I0, R0=self.R0_init
        )
        self.days, self.steps_per_day = check_time_parameters(cfg["days"], cfg["dt"])
        self.dt = float(cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivative(self, y):
        """Right-hand side of the SIR equations."""
        susceptible, infected, _ = y
        infection = self.beta * susceptible * infected / self.N
        recovery = self.gamma * infected
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Simulate and return daily arrays.

        Returns
        -------
        dict
            "time", "S", "I", "R" numpy arrays (day 0..days).
        """
        y0 = [self.S0, self.I0, self.R0_init]
        traj = rk4_integrate(self._derivative, y0, self.days, self.steps_per_day)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
