"""Susceptible-Infectious-Recovered (SIR) model with parameter validation."""

from __future__ import annotations

import logging
import math

import numpy as np

from models.base import conservation_error, derive_susceptible, integrate_rk4, safe_ratio
from models.validation import ParameterValidator, raise_if_invalid

logger = logging.getLogger(__name__)


class SIRModel:
    """SIR model: dS = -beta*S*I/N, dI = beta*S*I/N - gamma*I, dR = gamma*I.

    Config keys: N, beta, gamma, S0, I0, R0 (initial recovered count), days, dt.
    gamma = 0 is valid and reduces the model to the SI dynamics.
    """

    DEFAULTS = {
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
        "S0": None,
        "I0": 1,
        "R0": 0,
        "days": 100,
        "dt": 1.0,
    }

    def __init__(self, config=None):
        cfg = dict(self.DEFAULTS)
        cfg.update(config or {})
        if cfg.get("S0") is None:
            cfg["S0"] = derive_susceptible(cfg, ["I0", "R0"])
        raise_if_invalid(ParameterValidator().validate("sir", cfg))
        self.config = cfg
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = int(cfg["S0"])
        self.I0 = int(cfg["I0"])
        self.initial_recovered = int(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        # Basic reproduction number R0 = beta/gamma; infinite when gamma = 0.
        self.basic_reproduction_number = safe_ratio(self.beta, self.gamma)
        if self.gamma == 0:
            logger.info("gamma=0: recovery disabled, model reduces to SI dynamics")
        self.last_conservation_error = 0.0

    def _rhs(self, y):
        susceptible, infected, _recovered = y
        infection = self.beta * susceptible * infected / self.N
        recovery = self.gamma * infected
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self) -> dict:
        """Integrate the SIR model; returns arrays S, I and R, one value per day."""
        y0 = [self.S0, self.I0, self.initial_recovered]
        traj = integrate_rk4(self._rhs, y0, self.days, self.dt)
        self.last_conservation_error = conservation_error(traj, self.N)
        if not math.isfinite(self.last_conservation_error) or self.last_conservation_error > 1e-6 * self.N:
            logger.warning("SIR conservation error %.3g exceeds tolerance",
                           self.last_conservation_error)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy(), "R": traj[:, 2].copy()}
