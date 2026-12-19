"""Susceptible-Infectious (SI) epidemic model.

The population is split into susceptible (S) and infectious (I) individuals.
Transmission follows the frequency-dependent law::

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N

where ``beta`` is the per-contact transmission probability and ``r`` the
contact rate.
"""

import numpy as np

from models.ode_utils import (
    check_positive,
    integrate_daily,
    merge_config,
    steps_per_day,
    to_days,
)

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
    """SI model solved with a fixed-step RK4 integrator."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.days = to_days(cfg["days"])
        self.dt = cfg["dt"]
        self._validate()

    def _validate(self):
        """Check parameter validity and raise ValueError on problems."""
        check_positive("N", self.N)
        check_positive("beta", self.beta, allow_zero=True)
        check_positive("r", self.r, allow_zero=True)
        check_positive("S0", self.S0, allow_zero=True)
        check_positive("I0", self.I0, allow_zero=True)
        if not np.isclose(self.S0 + self.I0, self.N):
            raise ValueError(
                f"S0 + I0 must equal N (got {self.S0 + self.I0} and N={self.N})"
            )
        steps_per_day(self.dt)

    def _rhs(self, y):
        """Right-hand side of the SI equations."""
        s, i = y
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            ``"time"``: day indices 0..days; ``"S"``, ``"I"``: numpy arrays with
            one value per day from day 0 to day ``days``.
        """
        traj = integrate_daily(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0],
            "I": traj[:, 1],
        }
