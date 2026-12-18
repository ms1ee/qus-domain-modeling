"""Susceptible-Infectious-Recovered (SIR) model with parameter validation."""

import numpy as np

from models.common import integrate_daily, merge_config, to_float, to_int, validate_time
from models.parameter_validator import ParameterValidator

DEFAULT_CONFIG = {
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
    """SIR model: dS = -beta*S*I/N, dI = beta*S*I/N - gamma*I, dR = gamma*I.

    The config key ``R0`` is the initial number of recovered individuals; the
    basic reproduction number is available as ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        self.validator = ParameterValidator()
        self._apply(merge_config(DEFAULT_CONFIG, config))

    def _apply(self, cfg):
        """Validate ``cfg`` and store all attributes; raises ValueError on anomalies."""
        anomalies = self.validator.validate_sir(cfg)
        ParameterValidator.raise_if_invalid(anomalies)
        self.N = to_int("N", cfg["N"], minimum=1)
        self.beta = to_float("beta", cfg["beta"], minimum=0.0)
        self.gamma = to_float("gamma", cfg["gamma"], minimum=0.0)
        if self.gamma == 0:
            raise ValueError("gamma must be > 0 because R0 = beta/gamma is undefined")
        self.S0 = to_int("S0", cfg["S0"], minimum=0)
        self.I0 = to_int("I0", cfg["I0"], minimum=0)
        self.initial_recovered = to_int("R0", cfg["R0"], minimum=0)
        if self.S0 + self.I0 + self.initial_recovered != self.N:
            raise ValueError("abnormal initial conditions: S0+I0+R0 must equal N")
        self.days, self.dt = validate_time(cfg["days"], cfg["dt"])
        self.time_steps = self.days
        self.basic_reproduction_number = self.beta / self.gamma

    def _current_config(self):
        """Configuration dict built from the current attributes (used for re-validation)."""
        return {
            "N": self.N, "beta": self.beta, "gamma": self.gamma,
            "S0": self.S0, "I0": self.I0, "R0": self.initial_recovered,
            "days": self.days, "dt": self.dt,
        }

    def calculate_R0(self):
        """Basic reproduction number R0 = beta / gamma."""
        if self.gamma == 0:
            raise ValueError("gamma must be > 0 because R0 = beta/gamma is undefined")
        return self.beta / self.gamma

    def _derivative(self, y):
        """Right-hand side of the SIR equations for state y = [S, I, R]."""
        S, I, _ = y
        infection = self.beta * S * I / self.N
        recovery = self.gamma * I
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Simulate the model; returns arrays "S", "I", "R" (one value per day)."""
        self._apply(self._current_config())
        initial = [self.S0, self.I0, self.initial_recovered]
        traj = integrate_daily(self._derivative, initial, self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy(), "R": traj[:, 2].copy()}
