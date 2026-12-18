"""SEIR (Susceptible-Exposed-Infectious-Recovered) model (PRD 2.1)."""

import numpy as np

from config import DEFAULT_CONFIG
from models._common import (
    check_days,
    check_dt,
    check_nonnegative,
    check_population,
    check_positive,
    check_recovery_rate,
    merge_config,
    rk4_integrate,
)


class SEIRModel:
    """Deterministic SEIR model with contact rate r.

    Force of infection: beta * r * S * (I + latent_infectivity * E) / N.
    ``latent_infectivity`` = 0 means exposed individuals are not infectious,
    which is the standard SEIR assumption. Positive values are used by the
    latent-period comparison.
    Basic reproduction number: R0 = beta * r / gamma.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG["seir"], config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.gamma = check_recovery_rate(cfg["gamma"])
        self.r = check_nonnegative("r", cfg["r"])
        self.latent_infectivity = check_nonnegative(
            "latent_infectivity", cfg["latent_infectivity"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        self.S0 = check_nonnegative(
            "S0", cfg.get("S0", self.N - self.E0 - self.I0 - self.R0))
        check_population(self.N, {"S0": self.S0, "E0": self.E0,
                                  "I0": self.I0, "R0": self.R0})
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta * r / gamma."""
        return self.beta * self.r / self.gamma

    def _rhs(self, _t, y):
        """Right-hand side of the SEIR equations."""
        susceptible, exposed, infectious, _recovered = y
        force = (self.beta * self.r * susceptible
                 * (infectious + self.latent_infectivity * exposed) / self.N)
        progression = self.sigma * exposed
        recoveries = self.gamma * infectious
        return np.array([-force,
                         force - progression,
                         progression - recoveries,
                         recoveries])

    def run_simulation(self):
        """Run the simulation.

        Returns arrays "time", "S", "E", "I", "R" (days 0..days) and the float
        "R0_basic".
        """
        traj = rk4_integrate(self._rhs,
                             [self.S0, self.E0, self.I0, self.R0],
                             self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "R0_basic": float(self.basic_reproduction_number),
        }
