"""SIR (Susceptible-Infectious-Recovered) compartmental model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

Basic reproduction number: R0 = beta / gamma.
A recovery rate gamma = 0 is valid: the model then has no removal
(it is the SI model) and R0 is reported as infinity.
"""

import logging

import numpy as np

from models.common import basic_reproduction_number, integrate_rk4, sample_daily
from models.parameter_validator import ParameterValidator, is_real

logger = logging.getLogger(__name__)

DEFAULT_PARAMETERS = {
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
    """SIR epidemic model with parameter validation and edge-case handling."""

    def __init__(self, config=None):
        provided = dict(config or {})
        params = dict(DEFAULT_PARAMETERS)
        params.update(provided)
        if "S0" not in provided and all(is_real(params[k]) for k in ("N", "I0", "R0")):
            params["S0"] = params["N"] - params["I0"] - params["R0"]

        self.N = params["N"]
        self.population = self.N
        self.beta = params["beta"]
        self.gamma = params["gamma"]
        self.initialS = params["S0"]
        self.initialI = params["I0"]
        self.initialR = params["R0"]
        self.days = params["days"]
        self.simulationDays = self.days
        self.dt = params["dt"]

        self._validate()
        # Basic reproduction number (gamma = 0 handled without division by zero)
        self.R0 = basic_reproduction_number(self.beta, self.gamma)

    def _validate(self):
        """Raise ValueError with specific messages for any parameter anomaly."""
        errors = ParameterValidator().validate(
            "SIR", self.N, {"beta": self.beta, "gamma": self.gamma},
            {"S": self.initialS, "I": self.initialI, "R": self.initialR},
            self.days, self.dt)
        ParameterValidator.raise_if_invalid("SIR", errors)

    def run_simulation(self):
        """Integrate the model.

        Returns
        -------
        dict with keys "S", "I", "R": numpy arrays with one value per day (day 0..days).
        """
        self._validate()
        beta, gamma, n_pop = self.beta, self.gamma, self.N

        def rhs(y):
            s, i, _r = y
            infection = beta * s * i / n_pop
            return np.array([-infection, infection - gamma * i, gamma * i])

        y0 = [self.initialS, self.initialI, self.initialR]
        trajectory, steps = integrate_rk4(rhs, y0, self.days, self.dt)
        daily = sample_daily(trajectory, self.days, steps)
        return {"S": daily[:, 0].copy(), "I": daily[:, 1].copy(), "R": daily[:, 2].copy()}
