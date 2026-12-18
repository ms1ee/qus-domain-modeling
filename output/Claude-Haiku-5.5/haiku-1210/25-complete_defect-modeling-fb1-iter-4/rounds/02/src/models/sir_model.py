"""Susceptible-Infectious-Recovered (SIR) model.

Equations (frequency-dependent form):
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
The basic reproduction number is R0 = beta / gamma.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.base import (
    as_nonnegative,
    as_positive,
    as_positive_int,
    check_initial_sum,
    check_time_step,
    merge_config,
    resolve_susceptible,
    rk4_integrate,
)

# PRD defaults: beta=0.05, gamma=0.1, 100 days
DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,  # None -> N - I0 - R0
    "I0": 1,
    "R0": 0,  # initial recovered count
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR model simulated over a number of days."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Create the model.

        Args:
            config: optional dict with keys N, beta, gamma, S0, I0, R0, days, dt.
                R0 in the config is the initial recovered count.

        Raises:
            ValueError: if any parameter is invalid or the initial compartments
                do not add up to N.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.name = "SIR"
        self.N = as_positive_int("N", cfg["N"])
        self.beta = as_nonnegative("beta", cfg["beta"])
        self.gamma = as_positive("gamma", cfg["gamma"])
        self.I0 = as_nonnegative("I0", cfg["I0"])
        self.R_init = as_nonnegative("R0", cfg["R0"])
        self.S0 = resolve_susceptible(cfg, self.N, ["I0", "R0"])
        self.days = as_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        check_initial_sum({"S0": self.S0, "I0": self.I0, "R0": self.R_init}, self.N)
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivatives(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        s_val, i_val = y[0], y[1]
        infections = self.beta * s_val * i_val / self.N
        recoveries = self.gamma * i_val
        return np.array([-infections, infections - recoveries, recoveries])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the simulation.

        Returns:
            dict with keys "S", "I", "R": arrays of length days + 1.
        """
        trajectory = rk4_integrate(
            self._derivatives, [self.S0, self.I0, self.R_init], self.days, self.dt
        )
        return {
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
