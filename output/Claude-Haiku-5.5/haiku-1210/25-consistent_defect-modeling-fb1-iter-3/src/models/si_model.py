"""SI (Susceptible-Infectious) epidemic model."""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from models.base import (
    check_days,
    check_dt,
    check_nonnegative,
    check_positive,
    integrate_rk4,
    merge_config,
    to_finite_float,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999.0,
    "I0": 1.0,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N."""

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        if config is not None and "S0" not in config:
            # Derive S0 from N and I0 when the caller did not give it.
            cfg["S0"] = (
                to_finite_float("N", cfg["N"]) - to_finite_float("I0", cfg["I0"])
            )
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.r = check_nonnegative("r", cfg["r"])
        self.S0 = check_nonnegative("S0", cfg["S0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        if abs(self.S0 + self.I0 - self.N) > 1e-6 * max(1.0, self.N):
            raise ValueError(
                f"initial conditions S0+I0={self.S0 + self.I0} must equal N={self.N}"
            )

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Integrate the SI model and return daily S, I arrays (day 0 .. days)."""
        coefficient = self.beta * self.r
        population = self.N

        def derivatives(state: np.ndarray) -> np.ndarray:
            s_val, i_val = state
            new_infections = coefficient * s_val * i_val / population
            return np.array([-new_infections, new_infections])

        trajectory = integrate_rk4(derivatives, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
        }
