"""Deterministic SIR (Susceptible-Infectious-Recovered) model."""

import numpy as np

from app_config import DEFAULT_PARAMETERS
from models._common import (integrate_daily, require_days, require_number,
                            require_population, require_time_step)


class SIRModel:
    """SIR model with mass-action transmission.

    dS/dt = -beta*S*I/N,  dI/dt = beta*S*I/N - gamma*I,  dR/dt = gamma*I
    """

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = dict(DEFAULT_PARAMETERS["SIR"])
        cfg.update(user)
        self.config = cfg
        self.N = require_number("N", cfg["N"], minimum=0, allow_equal=False)
        self.beta = require_number("transmission rate beta", cfg["beta"], minimum=0)
        # A zero recovery rate gives an infinite R0, so it is rejected as a parameter error.
        self.gamma = require_number("recovery rate gamma", cfg["gamma"],
                                    minimum=0, allow_equal=False)
        self.I0 = require_number("I0", cfg["I0"], minimum=0)
        # Config key R0 is the initial recovered count (not the reproduction number).
        self.initial_R = require_number("R0 (initial recovered)", cfg["R0"], minimum=0)
        # If only N is overridden, the susceptible count follows N.
        if "S0" not in user:
            cfg["S0"] = self.N - self.I0 - self.initial_R
        self.S0 = require_number("S0", cfg["S0"], minimum=0)
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        require_population(self.N, {"S0": self.S0, "I0": self.I0,
                                    "R0": self.initial_R})

    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays "S", "I" and "R" (day 0..days).
        """

        def rhs(y):
            s, i, _ = y
            new_infections = self.beta * s * i / self.N
            recoveries = self.gamma * i
            return np.array([-new_infections, new_infections - recoveries, recoveries])

        traj = integrate_daily(rhs, [self.S0, self.I0, self.initial_R],
                               self.days, self.dt)
        return {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]}
