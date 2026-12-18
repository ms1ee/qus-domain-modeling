"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model.

Equations:
    force = beta * r * S * (I + eps * E) / N
    dS/dt = -force
    dE/dt =  force - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
eps is the relative infectiousness of exposed (incubating) individuals;
eps = 0 gives the standard SEIR model.
Basic reproduction number: R0 = beta * r / gamma.
"""

from __future__ import annotations

import numpy as np

from .ode_utils import integrate_rk4
from .validation import (check_days, check_dt, check_nonnegative,
                         check_population, check_positive)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,       # None -> N - E0 - I0 - R0
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,      # several months
    "dt": 0.1,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model with RK4 integration.

    ``config=None`` uses the PRD parameters: N=10000, S0=N-1, E0=0, I0=1, R0=0.
    """

    def __init__(self, config=None):
        cfg = {**DEFAULT_CONFIG, **(config or {})}
        self.name = "SEIR"
        self.N = int(check_positive("N", cfg["N"]))
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.contact_rate = check_nonnegative("r", cfg["r"])
        self.latent_infectiousness = check_nonnegative(
            "latent_infectiousness", cfg["latent_infectiousness"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = float(self.N - self.E0 - self.I0 - self.R0)
        else:
            self.S0 = check_nonnegative("S0", cfg["S0"])
        check_population(self.N, {"S0": self.S0, "E0": self.E0,
                                  "I0": self.I0, "R0": self.R0})
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.basic_reproduction_number = self.beta * self.contact_rate / self.gamma

    def _derivatives(self, _t, y):
        """Right-hand side of the SEIR equations."""
        susceptible, exposed, infectious, _recovered = y
        force = (self.beta * self.contact_rate * susceptible
                 * (infectious + self.latent_infectiousness * exposed) / self.N)
        progression = self.sigma * exposed
        recovery = self.gamma * infectious
        return np.array([-force, force - progression,
                         progression - recovery, recovery])

    def run_simulation(self) -> dict:
        """Simulate the model.

        Returns daily arrays under "S", "E", "I", "R", "time" and the float
        "R0_basic".
        """
        trajectory = integrate_rk4(self._derivatives,
                                   [self.S0, self.E0, self.I0, self.R0],
                                   self.days, self.dt)
        return {
            "S": trajectory[:, 0],
            "E": trajectory[:, 1],
            "I": trajectory[:, 2],
            "R": trajectory[:, 3],
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
