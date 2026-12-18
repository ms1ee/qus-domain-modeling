"""SI (Susceptible-Infectious) model with mass-action transmission."""

import numpy as np

from app_config import DEFAULT_PARAMETERS
from models._common import (integrate_daily, require_days, require_number,
                            require_population, require_time_step)


class SIModel:
    """Deterministic SI model.

    dS/dt = -r*beta*S*I/N,   dI/dt = r*beta*S*I/N
    """

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = dict(DEFAULT_PARAMETERS["SI"])
        cfg.update(user)
        self.config = cfg
        self.N = require_number("N", cfg["N"], minimum=0, allow_equal=False)
        self.beta = require_number("beta", cfg["beta"], minimum=0)
        self.r = require_number("r (contact rate)", cfg["r"], minimum=0)
        self.I0 = require_number("I0", cfg["I0"], minimum=0)
        # If only N is overridden, the susceptible count follows N.
        if "S0" not in user:
            cfg["S0"] = self.N - self.I0
        self.S0 = require_number("S0", cfg["S0"], minimum=0)
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        require_population(self.N, {"S0": self.S0, "I0": self.I0})

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays "S" and "I" (one value per day, day 0..days).
        """
        coeff = self.r * self.beta

        def rhs(y):
            s, i = y
            flow = coeff * s * i / self.N
            return np.array([-flow, flow])

        traj = integrate_daily(rhs, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0], "I": traj[:, 1]}
