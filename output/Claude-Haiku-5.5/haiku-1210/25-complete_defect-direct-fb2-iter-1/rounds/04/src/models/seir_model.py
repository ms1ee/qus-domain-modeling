"""Susceptible-Exposed-Infectious-Recovered (SEIR) model (PRD section 2.1)."""

import numpy as np

from models.integrator import euler_integrate
from validation import (check_nonnegative, check_population, check_positive,
                        check_time_params, merge_config)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectivity": 0.0,
}


class SEIRModel:
    """SEIR model integrated with the explicit daily Euler scheme.

    Attributes:
        N: Total population.

    The optional ``latent_infectivity`` (k >= 0) scales how strongly exposed
    individuals contribute to transmission: force of infection is
    beta*S*(I + k*E)/N. k = 0 reproduces the standard SEIR model.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        self.latent_infectivity = check_nonnegative(
            "latent_infectivity", cfg["latent_infectivity"])
        if "S0" in cfg:
            self.S0 = check_nonnegative("S0", cfg["S0"])
        else:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        check_population(self.N, {"S0": self.S0, "E0": self.E0,
                                  "I0": self.I0, "R0": self.R0})
        check_time_params(self.days, self.dt)

    def basic_reproduction_number(self):
        """Return the basic reproduction number beta / gamma."""
        return float(self.beta / self.gamma)

    def _derivative(self, y):
        """Right-hand side of the SEIR system."""
        susceptible, exposed, infectious, _ = y
        force = self.beta * susceptible * (
            infectious + self.latent_infectivity * exposed) / self.N
        progression = self.sigma * exposed
        recovery = self.gamma * infectious
        return np.array([-force, force - progression,
                         progression - recovery, recovery])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict: "time", "S", "E", "I", "R" arrays and "R0_basic" (float).
        """
        traj = euler_integrate(self._derivative,
                               [self.S0, self.E0, self.I0, self.R0],
                               self.days, self.dt)
        return {
            "time": np.arange(traj.shape[0], dtype=float),
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "R0_basic": self.basic_reproduction_number(),
        }
