"""Susceptible-Infectious-Recovered (SIR) epidemic model.

Equations::

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma. A recovery rate gamma = 0
is a valid setting: there is no recovery, the model reduces to the SI model
and R0 is reported as infinity (when beta > 0). Negative parameters are
rejected with a ValueError describing the problem.
"""

import math

import numpy as np

from .validation import ParameterValidator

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
    """SIR model with parameter validation and a basic reproduction number.

    ``R0`` in the configuration is the initial recovered count. The basic
    reproduction number is stored as ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.gamma = cfg["gamma"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self._validate()

    def _validate(self):
        """Validate parameters and refresh derived quantities."""
        validator = ParameterValidator()
        self.N = validator.positive_integer("N", self.N)
        self.beta = validator.non_negative("beta", self.beta)
        self.gamma = validator.non_negative("gamma", self.gamma)
        self.S0 = validator.non_negative("S0", self.S0)
        self.I0 = validator.non_negative("I0", self.I0)
        self.R0 = validator.non_negative("R0", self.R0)
        self.days, self.dt, self.steps_per_day = validator.time_parameters(self.days, self.dt)
        validator.population(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        self.basic_reproduction_number = self.compute_r0(self.beta, self.gamma)

    @staticmethod
    def compute_r0(beta, gamma):
        """Basic reproduction number beta/gamma, safe for gamma = 0."""
        if gamma == 0:
            return math.inf if beta > 0 else 0.0
        return beta / gamma

    def run_simulation(self):
        """Integrate the model.

        Returns a dict with numpy arrays "S", "I", "R" of length days + 1.
        """
        self._validate()
        h = 1.0 / self.steps_per_day
        s_now, i_now, r_now = float(self.S0), float(self.I0), float(self.R0)
        s_hist = np.empty(self.days + 1)
        i_hist = np.empty(self.days + 1)
        r_hist = np.empty(self.days + 1)
        s_hist[0], i_hist[0], r_hist[0] = s_now, i_now, r_now
        for day in range(1, self.days + 1):
            for _ in range(self.steps_per_day):
                new_infections = min(self.beta * s_now * i_now / self.N * h, s_now)
                new_recoveries = min(self.gamma * i_now * h, i_now + new_infections)
                s_now -= new_infections
                i_now += new_infections - new_recoveries
                r_now += new_recoveries
            s_hist[day], i_hist[day], r_hist[day] = s_now, i_now, r_now
        return {"S": s_hist, "I": i_hist, "R": r_hist}
