"""Classic SIR (Susceptible-Infectious-Recovered) model.

    dS/dt = -beta * S * I / N
    dI/dt = beta * S * I / N - gamma * I
    dR/dt = gamma * I
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.common import (check_days, check_dt, check_non_negative,
                           check_positive, rk4_integrate, to_float)

DEFAULT_CONFIG: Dict[str, Any] = {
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
    """SIR epidemic model.

    The config key "R0" denotes the initial number of recovered individuals.
    The basic reproduction number is available through
    `basic_reproduction_number()`.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = int(check_positive("N", cfg["N"]))
        self.beta = check_non_negative("beta", cfg["beta"])
        self.gamma = to_float("gamma", cfg["gamma"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        if cfg.get("S0") is None:
            self.S0 = float(self.N - self.I0 - self.R0)
        else:
            self.S0 = check_non_negative("S0", cfg["S0"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self._validate()

    def _validate(self) -> None:
        """Check parameter combinations; raises ValueError for invalid input."""
        if self.beta < 0:
            raise ValueError(f"transmission rate beta must be non-negative, got {self.beta}")
        if self.gamma <= 0:
            raise ValueError(
                f"recovery rate gamma must be positive, got {self.gamma}; "
                "R0 = beta/gamma is undefined without recovery"
            )
        if self.S0 + self.I0 + self.R0 > self.N:
            raise ValueError(
                f"S0 + I0 + R0 ({self.S0 + self.I0 + self.R0}) exceeds N ({self.N})"
            )

    def basic_reproduction_number(self) -> float:
        """Return R0 = beta / gamma."""
        self._validate()
        return self.beta / self.gamma

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the simulation.

        Returns arrays "S", "I", "R" and "time" with one value per day.
        """
        self._validate()
        beta, gamma, n_pop = self.beta, self.gamma, float(self.N)

        def deriv(y: np.ndarray) -> np.ndarray:
            s, i = y[0], y[1]
            new_infections = beta * s * i / n_pop
            return np.array([-new_infections,
                             new_infections - gamma * i,
                             gamma * i])

        history = rk4_integrate(deriv, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": history[:, 0],
            "I": history[:, 1],
            "R": history[:, 2],
        }
