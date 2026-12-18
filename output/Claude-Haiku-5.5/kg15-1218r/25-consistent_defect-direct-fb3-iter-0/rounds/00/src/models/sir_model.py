"""Susceptible-Infectious-Recovered (SIR) model with parameter validation.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma. A recovery rate of zero is
valid: the model then reduces to the SI model and R0 is reported as infinity.
The config key ``R0`` is the initial number of recovered individuals.
"""

import logging

import numpy as np

from models._common import (ConfigErrors, check_days, check_number,
                            check_population, integrate_daily, steps_per_day)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR epidemic model with validated parameters and daily output."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        errors = ConfigErrors()
        self.N = errors.run(lambda: check_number("N", cfg["N"], minimum=0, strict_min=True))
        self.beta = errors.run(lambda: check_number("beta", cfg["beta"], minimum=0))
        self.gamma = errors.run(lambda: check_number("gamma", cfg["gamma"], minimum=0))
        self.S0 = errors.run(lambda: check_number("S0", cfg["S0"], minimum=0))
        self.I0 = errors.run(lambda: check_number("I0", cfg["I0"], minimum=0))
        self.R0 = errors.run(lambda: check_number("R0 (initial recovered)", cfg["R0"], minimum=0))
        self.days = errors.run(lambda: check_days(cfg["days"]))
        self.dt = cfg["dt"]
        self.steps_per_day = errors.run(lambda: steps_per_day(cfg["dt"]))
        if None not in (self.N, self.S0, self.I0, self.R0):
            errors.run(lambda: check_population(
                self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0}))
        errors.raise_if_any("Invalid SIR model configuration")

        if self.gamma == 0:
            logger.warning("gamma = 0: no recovery; the SIR model reduces to the SI model")
        self.basic_reproduction_number = self._compute_r0()
        self.S = None
        self.I = None
        self.R = None

    def _compute_r0(self):
        """Basic reproduction number beta/gamma, guarding against division by zero."""
        if self.gamma == 0:
            return float("inf") if self.beta > 0 else 0.0
        return self.beta / self.gamma

    def _derivative(self, y):
        """Right-hand side of the SIR equations."""
        S, I, _ = y
        new = self.beta * S * I / self.N
        return np.array([-new, new - self.gamma * I, self.gamma * I])

    def run_simulation(self):
        """Integrate from day 0 to ``days``; return daily arrays under 'S', 'I' and 'R'."""
        traj = integrate_daily(self._derivative, [self.S0, self.I0, self.R0], self.days,
                               self.steps_per_day)
        self.S = traj[:, 0].copy()
        self.I = traj[:, 1].copy()
        self.R = traj[:, 2].copy()
        return {"S": self.S.copy(), "I": self.I.copy(), "R": self.R.copy()}
