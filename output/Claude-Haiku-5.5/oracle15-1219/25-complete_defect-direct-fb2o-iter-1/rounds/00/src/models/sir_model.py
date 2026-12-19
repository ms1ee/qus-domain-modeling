"""Susceptible-Infectious-Recovered (SIR) epidemic model.

Frequency-dependent transmission::

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is ``R0 = beta / gamma``.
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
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model solved with a fixed-step RK4 integrator.

    Attributes
    ----------
    R0 : float
        Initial number of recovered individuals (config key ``R0``).
    basic_reproduction_number : float
        ``beta / gamma``.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.gamma = cfg["gamma"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = to_days(cfg["days"])
        self.dt = cfg["dt"]
        self._validate()
        self.basic_reproduction_number = self.beta / self.gamma

    def _validate(self):
        """Check parameter validity and raise ValueError on problems."""
        check_positive("N", self.N)
        check_positive("beta", self.beta, allow_zero=True)
        check_positive("gamma", self.gamma)
        check_positive("S0", self.S0, allow_zero=True)
        check_positive("I0", self.I0, allow_zero=True)
        check_positive("R0", self.R0, allow_zero=True)
        total = self.S0 + self.I0 + self.R0
        if not np.isclose(total, self.N, rtol=1e-9, atol=1e-6):
            raise ValueError(
                f"S0 + I0 + R0 must equal N (got {total} and N={self.N})"
            )
        steps_per_day(self.dt)

    def _rhs(self, y):
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            ``"time"``, ``"S"``, ``"I"``, ``"R"`` (numpy arrays, days 0..days).
        """
        traj = integrate_daily(
            self._rhs, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0],
            "I": traj[:, 1],
            "R": traj[:, 2],
        }
