"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (N = S + E + I + R constant), with lambda the force of infection:
    lambda = beta * r * S * (I + k * E) / N     (k = latent_infectiousness)
    dS/dt = -lambda
    dE/dt =  lambda - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
With k = 0 the exposed individuals are not infectious. The basic reproduction
number is R0 = beta * r * (k / sigma + 1 / gamma).
"""

import numpy as np

from config import DEFAULT_SEIR_CONFIG, merge_config
from numerics import rk4_integrate
from validation import (
    check_days,
    check_dt,
    check_non_negative,
    check_population,
    check_positive,
)


class SEIRModel:
    """Deterministic SEIR model integrated with a fourth-order Runge-Kutta scheme."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: optional dict overriding DEFAULT_SEIR_CONFIG. With config=None the
                PRD parameters are used (N=10000, S0=N-1, E0=0, I0=1, R0=0).
                Keys: N, beta, sigma, gamma, r, E0, I0, R0, S0 (optional),
                days, dt, latent_infectiousness (optional, default 0).

        Raises:
            ValueError: if any parameter is invalid.
        """
        cfg = merge_config(DEFAULT_SEIR_CONFIG, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.r = check_non_negative("r", cfg["r"])
        self.latent_infectiousness = check_non_negative(
            "latent_infectiousness", cfg.get("latent_infectiousness", 0.0)
        )
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R_init = check_non_negative("R0", cfg["R0"])
        s0_value = cfg.get("S0")
        if s0_value is None:
            s0_value = self.N - self.E0 - self.I0 - self.R_init
        self.S0 = check_non_negative("S0", s0_value)
        check_population(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R_init},
        )
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.R0_basic = self.beta * self.r * (
            self.latent_infectiousness / self.sigma + 1.0 / self.gamma
        )

    def _derivatives(self, state):
        """Return the time derivatives of [S, E, I, R]."""
        s_val, e_val, i_val, _ = state
        force = self.beta * self.r * s_val * (
            i_val + self.latent_infectiousness * e_val
        ) / self.N
        progression = self.sigma * e_val
        recovery = self.gamma * i_val
        return np.array([-force, force - progression, progression - recovery, recovery])

    def run_simulation(self):
        """Simulate from day 0 to day ``days``.

        Returns:
            dict with numpy arrays "S", "E", "I", "R" (one value per day, length
            days+1), "time" (day index) and "R0_basic" (float).
        """
        trajectory = rk4_integrate(
            self._derivatives,
            [self.S0, self.E0, self.I0, self.R_init],
            self.days,
            self.dt,
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "R0_basic": float(self.R0_basic),
        }
