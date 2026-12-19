"""SI (Susceptible-Infectious) epidemic model.

Transmission term: beta * r * S * I / N, where beta is the per-contact
transmission probability and r the contact rate.
"""

import numpy as np

from .common import clip_non_negative, integrate_ode
from .validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """Susceptible-Infectious model with a constant total population."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.simulation_days = cfg["days"]
        self.dt = cfg["dt"]
        self.time = None
        self._validate()

    def _validate(self):
        """Raise ValueError if any parameter is invalid."""
        validator = ParameterValidator("SI")
        validator.check_population(self.N)
        validator.check_non_negative("beta", self.beta)
        validator.check_non_negative("r", self.r)
        validator.check_time(self.simulation_days, self.dt)
        validator.check_initial_conditions({"S0": self.S0, "I0": self.I0}, self.N)
        validator.raise_if_invalid()

    def run_simulation(self):
        """Integrate the SI model.

        Returns:
            dict with numpy arrays "S" and "I", one value per day (day 0 .. days).
        """
        self._validate()
        N = float(self.N)
        beta = float(self.beta)
        r = float(self.r)

        def rhs(_t, y):
            S, I = y
            new_infections = beta * r * S * I / N
            return [-new_infections, new_infections]

        days = int(self.simulation_days)
        traj = clip_non_negative(
            integrate_ode(rhs, [float(self.S0), float(self.I0)], days, self.dt))
        self.time = np.arange(days + 1, dtype=float)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
