"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Mass-action form (beta is the per-day contact rate of an infectious person):

    new_exposed = beta * S * (I + eps * E)
    dS/dt = -new_exposed
    dE/dt =  new_exposed - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

eps is the relative infectiousness of exposed (latent) individuals. eps = 0
gives the standard SEIR model; eps > 0 is used for the latent-period study.
The equations are integrated in continuous time with ``integrate_daily``.
"""

import numpy as np

from models._ode import integrate_daily, merge_config
from validation import (check_non_negative, check_population, check_positive,
                        check_positive_int, check_time_step)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "exposed_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model with optional infectiousness of exposed individuals."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: Optional dictionary. Missing keys take the PRD values
                (N=10000, beta=0.03, sigma=0.1, gamma=0.1, E0=0, I0=1, R0=0,
                160 days). S0 defaults to N - E0 - I0 - R0 (= N - 1).

        Raises:
            ValueError: If a parameter is invalid.
        """
        user_config = config if config is not None else {}
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.initial_recovered = check_non_negative("R0", cfg["R0"])
        if "S0" in user_config:
            s0 = user_config["S0"]
        else:
            s0 = self.N - self.E0 - self.I0 - self.initial_recovered
        self.S0 = check_non_negative("S0", s0)
        self.N = check_population(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0,
             "R0": self.initial_recovered},
        )
        self.exposed_infectiousness = check_non_negative(
            "exposed_infectiousness", cfg["exposed_infectiousness"]
        )
        self.days = check_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        self.R0_basic = self.beta / self.gamma

    def _rhs(self, y, t):
        """Right-hand side of the SEIR equations (mass action)."""
        susceptible, exposed, infectious, _ = y
        new_exposed = self.beta * susceptible * (
            infectious + self.exposed_infectiousness * exposed)
        progression = self.sigma * exposed
        recoveries = self.gamma * infectious
        return [-new_exposed, new_exposed - progression,
                progression - recoveries, recoveries]

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict: Keys "time", "S", "E", "I", "R" (numpy arrays, one value per
            day from day 0 to day ``days``) and "R0_basic" (float, beta / gamma).
        """
        y0 = [self.S0, self.E0, self.I0, self.initial_recovered]
        solution = integrate_daily(self._rhs, y0, self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": solution[:, 0].copy(),
            "E": solution[:, 1].copy(),
            "I": solution[:, 2].copy(),
            "R": solution[:, 3].copy(),
            "R0_basic": float(self.R0_basic),
        }
