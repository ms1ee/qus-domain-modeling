"""Susceptible-Infectious (SI) epidemic model.

Equations (contact rate r, transmission rate beta, total population N)::

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N

The system is integrated with the explicit Euler method using
``steps_per_day = 1 / dt`` sub-steps per simulated day.
"""

import numpy as np

from .validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """Susceptible-Infectious model with validated parameters."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self._validate()

    def _validate(self):
        """Validate all parameters; raises ValueError (ValidationError) on problems."""
        validator = ParameterValidator()
        self.N = validator.positive_integer("N", self.N)
        self.beta = validator.non_negative("beta", self.beta)
        self.r = validator.non_negative("r", self.r)
        self.S0 = validator.non_negative("S0", self.S0)
        self.I0 = validator.non_negative("I0", self.I0)
        self.days, self.dt, self.steps_per_day = validator.time_parameters(self.days, self.dt)
        validator.population(self.N, {"S0": self.S0, "I0": self.I0})

    @property
    def contact_rate(self):
        """Contact rate r (alias)."""
        return self.r

    @property
    def initial_susceptible(self):
        """Initial susceptible count (alias)."""
        return self.S0

    @property
    def initial_infectious(self):
        """Initial infectious count (alias)."""
        return self.I0

    def run_simulation(self):
        """Integrate the model.

        Returns a dict with numpy arrays "S" and "I" of length days + 1
        (day 0 through day ``days``).
        """
        self._validate()
        h = 1.0 / self.steps_per_day
        rate = self.beta * self.r / self.N
        s_now, i_now = float(self.S0), float(self.I0)
        s_hist = np.empty(self.days + 1)
        i_hist = np.empty(self.days + 1)
        s_hist[0], i_hist[0] = s_now, i_now
        for day in range(1, self.days + 1):
            for _ in range(self.steps_per_day):
                new_infections = min(rate * s_now * i_now * h, s_now)
                s_now -= new_infections
                i_now += new_infections
            s_hist[day], i_hist[day] = s_now, i_now
        return {"S": s_hist, "I": i_hist}
