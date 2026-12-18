"""Susceptible-Infectious-Recovered (SIR) model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta / gamma.
"""

from __future__ import annotations

import logging

import numpy as np

from validation import ensure_valid, validate_model_inputs
from .common import basic_reproduction_number, integrate_rk4, merge_config

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,       # initial number of recovered individuals
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR epidemic model simulated with fixed-step RK4 integration."""

    def __init__(self, config=None):
        """Create the model and validate its parameters.

        Args:
            config: Optional mapping overriding ``DEFAULT_CONFIG``. Keys:
                N, beta, gamma, S0, I0, R0 (initial recovered), days, dt.

        Raises:
            ValueError: With a descriptive message for invalid parameters
                (negative values, out-of-range values, abnormal initial
                conditions, incorrect time parameters, abnormal population).
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.gamma = cfg["gamma"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.recovered0 = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        ensure_valid(validate_model_inputs(
            "SIR", self.N,
            {"beta": self.beta, "gamma": self.gamma},
            {"S0": self.S0, "I0": self.I0, "R0": self.recovered0},
            self.days, self.dt,
        ))
        self.warnings = []
        if float(self.gamma) == 0.0:
            msg = ("gamma=0: no recovery occurs and the basic reproduction number "
                   "R0=beta/gamma is undefined (infinite); results are still computed")
            self.warnings.append(msg)
            logger.warning(msg)
        # Basic reproduction number; infinite (not an exception) when gamma == 0.
        self.R0_basic = basic_reproduction_number(self.beta, self.gamma)

    def _deriv(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns:
            Dictionary with arrays ``"S"``, ``"I"``, ``"R"`` (length days+1),
            ``"time"`` and the scalar ``"R0_basic"``.
        """
        y0 = [self.S0, self.I0, self.recovered0]
        data = integrate_rk4(self._deriv, y0, self.days, self.dt)
        return {
            "time": np.arange(int(self.days) + 1, dtype=float),
            "S": data[:, 0],
            "I": data[:, 1],
            "R": data[:, 2],
            "R0_basic": self.R0_basic,
        }
