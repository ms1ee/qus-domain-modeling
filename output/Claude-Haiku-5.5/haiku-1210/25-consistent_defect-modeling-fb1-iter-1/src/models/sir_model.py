"""Susceptible-Infectious-Recovered (SIR) model.

Per-day equations::

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma. A recovery rate gamma = 0
is valid and reduces the model to SI (R0 is then infinite).
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import numpy as np

from .numerics import integrate_daily
from .validation import (check_compartments, check_population, check_rate,
                         check_time, merge_config, raise_on_errors, safe_ratio)

logger = logging.getLogger(__name__)

# Upper bound for the per-day recovery rate; larger values are unphysical.
MAX_GAMMA = 1.0

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR epidemic model with parameter validation and edge-case handling."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Create and validate the model.

        Args:
            config: Optional overrides of DEFAULT_CONFIG. The key "R0" is the
                initial number of recovered individuals.

        Raises:
            ValueError: With specific messages for every invalid parameter
                (negative values, out-of-range values, abnormal initial
                conditions, incorrect time settings, abnormal population).
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        raise_on_errors(
            check_population(cfg["N"])
            + check_rate("beta", cfg["beta"])
            + check_rate("gamma", cfg["gamma"], upper=MAX_GAMMA)
            + check_time(cfg["days"], cfg["dt"])
            + check_compartments(cfg["N"], {"S0": cfg["S0"],
                                            "I0": cfg["I0"],
                                            "R0": cfg["R0"]})
        )
        self.config = cfg
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.R0_initial = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])

        self.warnings: List[str] = []
        if self.gamma == 0:
            message = ("gamma=0: no recovery occurs, the model reduces to the SI "
                       "model and the basic reproduction number is infinite")
            self.warnings.append(message)
            logger.warning(message)
        # R0 = beta / gamma, computed without raising on division by zero.
        self.basic_reproduction_number = safe_ratio(self.beta, self.gamma)

    def get_basic_reproduction_number(self) -> float:
        """Return R0 = beta / gamma (inf when gamma is 0, nan when undefined)."""
        return self.basic_reproduction_number

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        S, I, _ = y
        new_infections = self.beta * S * I / self.N
        recoveries = self.gamma * I
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Integrate the model.

        Returns:
            Dict with keys "S", "I", "R": arrays with one value per day
            from day 0 to day ``days``.
        """
        traj = integrate_daily(self._rhs,
                               [self.S0, self.I0, self.R0_initial],
                               self.days, self.dt)
        return {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]}
