"""Susceptible-Infectious (SI) model.

Equations (contact-based form):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.base import (
    as_nonnegative,
    as_positive_int,
    check_initial_sum,
    check_time_step,
    merge_config,
    resolve_susceptible,
    rk4_integrate,
)

# PRD defaults: N=10000, beta=0.01, r=10, S[0]=9999, I[0]=1, 200 days
DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": None,  # None -> N - I0
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """Susceptible-Infectious model simulated over a number of days."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Create the model.

        Args:
            config: optional dict with keys N, beta, r, S0, I0, days, dt.
                Missing keys take the PRD defaults.

        Raises:
            ValueError: if any parameter is invalid or S0 + I0 != N.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.name = "SI"
        self.N = as_positive_int("N", cfg["N"])
        self.beta = as_nonnegative("beta", cfg["beta"])
        self.r = as_nonnegative("r", cfg["r"])
        self.I0 = as_nonnegative("I0", cfg["I0"])
        self.S0 = resolve_susceptible(cfg, self.N, ["I0"])
        self.days = as_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        check_initial_sum({"S0": self.S0, "I0": self.I0}, self.N)

    def _derivatives(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        s_val, i_val = y[0], y[1]
        new_infections = self.beta * self.r * s_val * i_val / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the simulation.

        Returns:
            dict with keys "S" and "I": arrays of length days + 1 (day 0 .. days).
        """
        trajectory = rk4_integrate(
            self._derivatives, [self.S0, self.I0], self.days, self.dt
        )
        return {"S": trajectory[:, 0].copy(), "I": trajectory[:, 1].copy()}
