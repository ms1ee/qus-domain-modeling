"""Susceptible-Infectious-Recovered (SIR) model.

Equations (N = S + I + R constant):
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
The basic reproduction number is R0 = beta / gamma.
"""

import numpy as np

from config import DEFAULT_SIR_CONFIG, merge_config
from numerics import rk4_integrate
from validation import (
    check_days,
    check_dt,
    check_finite,
    check_non_negative,
    check_population,
    check_positive,
)


class SIRModel:
    """Deterministic SIR model integrated with a fourth-order Runge-Kutta scheme."""

    def __init__(self, config=None):
        """Create the model and validate its parameters.

        Args:
            config: optional dict overriding DEFAULT_SIR_CONFIG
                (keys N, beta, gamma, S0, I0, R0, days, dt). R0 is the initial
                number of recovered individuals.

        Raises:
            ValueError: for a negative transmission rate, a non-positive recovery
                rate (R0 = beta/gamma would be undefined) or any other invalid value.
        """
        cfg = merge_config(DEFAULT_SIR_CONFIG, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        gamma = check_finite("gamma", cfg["gamma"])
        if gamma <= 0.0:
            raise ValueError(
                "recovery rate gamma must be positive; a zero recovery rate makes "
                "R0 = beta/gamma undefined"
            )
        self.gamma = gamma
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R_init = check_non_negative("R0", cfg["R0"])
        check_population(
            self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R_init}
        )
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivatives(self, state):
        """Return the time derivatives of [S, I, R]."""
        s_val, i_val, _ = state
        infection = self.beta * s_val * i_val / self.N
        recovery = self.gamma * i_val
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Simulate from day 0 to day ``days``.

        Returns:
            dict with numpy arrays "S", "I", "R" (one value per day, length days+1)
            and "time" (day index).
        """
        trajectory = rk4_integrate(
            self._derivatives,
            [self.S0, self.I0, self.R_init],
            self.days,
            self.dt,
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
