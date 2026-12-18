"""SI (Susceptible-Infectious) compartmental model.

Mass-action contact model with contact rate r:
    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
"""

import numpy as np

from models.common import integrate_rk4, sample_daily
from models.parameter_validator import ParameterValidator, is_real

DEFAULT_PARAMETERS = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI epidemic model with daily output."""

    def __init__(self, config=None):
        provided = dict(config or {})
        params = dict(DEFAULT_PARAMETERS)
        params.update(provided)
        if "S0" not in provided and is_real(params["N"]) and is_real(params["I0"]):
            params["S0"] = params["N"] - params["I0"]

        self.N = params["N"]
        self.population = self.N
        self.beta = params["beta"]
        self.r = params["r"]
        self.contactRate = self.r
        self.S0 = params["S0"]
        self.I0 = params["I0"]
        self.initialS = self.S0
        self.initialI = self.I0
        self.days = params["days"]
        self.simulationDays = self.days
        self.dt = params["dt"]
        self._validate()

    def _validate(self):
        """Raise ValueError if any parameter is anomalous."""
        errors = ParameterValidator().validate(
            "SI", self.N, {"beta": self.beta, "r": self.r},
            {"S": self.S0, "I": self.I0}, self.days, self.dt)
        ParameterValidator.raise_if_invalid("SI", errors)

    def run_simulation(self):
        """Integrate the model and return daily values.

        Returns
        -------
        dict with keys "S" and "I": numpy arrays with one value per day (day 0..days).
        """
        self._validate()
        k = self.beta * self.r / self.N

        def rhs(y):
            s, i = y
            flow = k * s * i
            return np.array([-flow, flow])

        trajectory, steps = integrate_rk4(rhs, [self.S0, self.I0], self.days, self.dt)
        daily = sample_daily(trajectory, self.days, steps)
        return {"S": daily[:, 0].copy(), "I": daily[:, 1].copy()}
