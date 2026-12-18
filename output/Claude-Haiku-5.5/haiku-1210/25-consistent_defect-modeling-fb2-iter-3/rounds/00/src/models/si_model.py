"""Susceptible-Infectious (SI) model.

Equations (N total population, r contact rate):
    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
"""

import numpy as np

from models.base import EpidemicModel, build_config, integrate_daily, raise_on_invalid
from parameter_validator import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel(EpidemicModel):
    """Susceptible-Infectious model with a 200-day default simulation."""

    def __init__(self, config=None):
        """Create the model. Config keys: N, beta, r, S0, I0, days, dt.

        S0 defaults to N - I0 when not supplied.
        """
        cfg = build_config(DEFAULT_CONFIG, config, ("S0", ["I0"]))
        validator = ParameterValidator()
        validator.validate_si(cfg)
        raise_on_invalid(validator)

        super().__init__("SI", cfg["days"], cfg["dt"])
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.result = None

    def _rhs(self):
        """Return the right-hand side function of the SI equations."""
        coefficient = self.beta * self.r / float(self.N)

        def rhs(_t, y):
            s_val, i_val = y
            new_infections = coefficient * s_val * i_val
            return [-new_infections, new_infections]

        return rhs

    def run_simulation(self):
        """Integrate the model.

        Returns
        -------
        dict
            ``"S"`` and ``"I"``: numpy arrays with one value per day (day 0 .. days).
        """
        trajectory = integrate_daily(
            self._rhs(), [self.S0, self.I0], self.simulation_days, self.time_step_days
        )
        self.result = {"S": trajectory[:, 0], "I": trajectory[:, 1]}
        return self.result
