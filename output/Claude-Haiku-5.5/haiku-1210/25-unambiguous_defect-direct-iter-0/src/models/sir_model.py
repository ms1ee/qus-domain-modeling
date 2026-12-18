"""Susceptible-Infectious-Recovered (SIR) model.

Equations (integrated with RK4)::

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
"""

import numpy as np

from models.integrators import rk4_integrate
from validation import require_nonnegative, require_positive, require_sum_equal

DEFAULT_CONFIG = {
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
    """SIR model with mass-action transmission and linear recovery."""

    def __init__(self, config=None):
        self.config = dict(DEFAULT_CONFIG)
        self.config.update(config or {})
        for key, value in self.config.items():
            setattr(self, key, value)
        self._validate()
        self.result = None

    def _validate(self):
        """Raise ``ValueError`` for unusual or invalid parameter values.

        A zero recovery rate makes R0 undefined and a negative transmission
        rate is not physical; both are rejected with a descriptive message so
        callers can report the problem without crashing.
        """
        require_positive("N", self.N)
        require_nonnegative("beta", self.beta)
        try:
            gamma_value = float(self.gamma)
        except (TypeError, ValueError):
            raise ValueError(f"recovery rate gamma must be numeric, got {self.gamma!r}") from None
        if gamma_value == 0:
            raise ValueError(
                "recovery rate gamma must be positive; gamma=0 gives an undefined "
                "basic reproduction number and no recovery")
        require_positive("gamma", self.gamma)
        require_nonnegative("S0", self.S0)
        require_nonnegative("I0", self.I0)
        require_nonnegative("R0", self.R0)
        require_sum_equal("N", self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        require_positive("days", self.days)
        require_positive("dt", self.dt)

    def basic_reproduction_number(self):
        """Return R0 = beta / gamma."""
        return float(self.beta) / float(self.gamma)

    def run_simulation(self):
        """Integrate the model.

        Returns
        -------
        dict
            ``"S"``, ``"I"``, ``"R"`` arrays (one value per day, day 0 to day
            ``days``) and ``"time"`` (day index array).
        """
        self._validate()
        population = float(self.N)
        beta = float(self.beta)
        gamma = float(self.gamma)

        def rhs(y):
            s_comp, i_comp, _ = y
            new_infections = beta * s_comp * i_comp / population
            return np.array([-new_infections,
                             new_infections - gamma * i_comp,
                             gamma * i_comp])

        traj = rk4_integrate(rhs, [self.S0, self.I0, self.R0], self.days, self.dt)
        self.result = {
            "time": np.arange(traj.shape[0]),
            "S": traj[:, 0],
            "I": traj[:, 1],
            "R": traj[:, 2],
        }
        return self.result
