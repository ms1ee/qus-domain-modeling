"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model."""

import numpy as np

from models._common import (
    check_days,
    check_non_negative,
    check_population,
    check_positive,
    merge_config,
)
from models._integrator import check_time_step, integrate_daily

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,  # None -> N - E0 - I0 - R0 (equals N-1 for the PRD defaults)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    # Relative infectiousness of exposed individuals (0 = not infectious,
    # which is the standard SEIR model; 1 = as infectious as infectious people).
    "exposed_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model with optional infectiousness during the latent period.

    Force of infection: beta * S * (I + eps * E) / N, where eps is
    exposed_infectiousness. The basic reproduction number is
    R0 = beta * (1 + eps) / gamma, which reduces to beta / gamma for eps = 0.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0_init = check_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0_init
        else:
            self.S0 = check_non_negative("S0", cfg["S0"])
        self.epsilon = check_non_negative(
            "exposed_infectiousness", cfg["exposed_infectiousness"]
        )
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        check_population(
            self.N, S=self.S0, E=self.E0, I=self.I0, R=self.R0_init
        )

    def _rhs(self, t, y):
        """Right-hand side of the SEIR equations."""
        S, E, I, _ = y
        force = self.beta * S * (I + self.epsilon * E) / self.N
        progression = self.sigma * E
        recoveries = self.gamma * I
        return np.array([-force, force - progression, progression - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation and return daily S, E, I, R and time arrays."""
        y = integrate_daily(
            self._rhs,
            [self.S0, self.E0, self.I0, self.R0_init],
            self.days,
            self.dt,
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": y[:, 0].copy(),
            "E": y[:, 1].copy(),
            "I": y[:, 2].copy(),
            "R": y[:, 3].copy(),
            "R0_basic": float(self.beta * (1.0 + self.epsilon) / self.gamma),
        }
