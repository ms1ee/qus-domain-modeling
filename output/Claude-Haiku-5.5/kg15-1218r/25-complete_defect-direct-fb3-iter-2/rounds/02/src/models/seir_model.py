"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Discrete time-step update (one step per dt):
    infection = beta * S * (I + eps * E) / N
    dS = -infection
    dE = infection - sigma * E
    dI = sigma * E - gamma * I
    dR = gamma * I

``eps`` (config key ``E_infectivity``, default 0) is the relative
infectiousness of exposed individuals during the incubation period.
"""

import numpy as np

from models.common import (check_population, check_rates, check_time, euler_integrate,
                           get_float, merge_config)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "E_infectivity": 0.0,
    "days": 160,
    "dt": 1.0,
}


class SEIRModel:
    """SEIR compartmental model with optional infectiousness during latency."""

    def __init__(self, config=None):
        self.config = merge_config(DEFAULT_CONFIG, config)
        cfg = self.config
        self.N = get_float(cfg, "N")
        self.beta = get_float(cfg, "beta")
        self.sigma = get_float(cfg, "sigma")
        self.gamma = get_float(cfg, "gamma")
        self.S0 = get_float(cfg, "S0")
        self.E0 = get_float(cfg, "E0")
        self.I0 = get_float(cfg, "I0")
        self.R0 = get_float(cfg, "R0")
        self.E_infectivity = get_float(cfg, "E_infectivity")
        self.dt = get_float(cfg, "dt")
        self.days = check_time(get_float(cfg, "days"), self.dt)
        self._validate()

    def _validate(self):
        """Check populations, rates and the latent infectivity factor."""
        check_population(self.N, {"S0": self.S0, "E0": self.E0,
                                  "I0": self.I0, "R0": self.R0})
        check_rates({"beta": self.beta, "sigma": self.sigma, "gamma": self.gamma,
                     "E_infectivity": self.E_infectivity})
        if self.sigma <= 0:
            raise ValueError("sigma (incubation-to-infection rate) must be positive")
        if self.gamma <= 0:
            raise ValueError("gamma (recovery rate) must be positive")
        if self.E_infectivity > 1.0:
            raise ValueError("E_infectivity must lie in [0, 1]")

    def basic_reproduction_number(self):
        """Return the basic reproduction number R0 = beta / gamma.

        Raises:
            ValueError: if gamma is not positive.
        """
        if self.gamma <= 0:
            raise ValueError("gamma must be positive to compute R0")
        return self.beta / self.gamma

    def _derivative(self, y):
        """Per-day change of the SEIR compartments for state y = [S, E, I, R]."""
        s, e, i, _ = y
        infection = self.beta * s * (i + self.E_infectivity * e) / self.N
        progression = self.sigma * e
        recovery = self.gamma * i
        return np.array([-infection, infection - progression, progression - recovery, recovery])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with numpy arrays "S", "E", "I", "R", "time", and the float
            "R0_basic" (basic reproduction number).
        """
        states = euler_integrate(self._derivative,
                                 [self.S0, self.E0, self.I0, self.R0],
                                 self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": states[:, 0].copy(),
            "E": states[:, 1].copy(),
            "I": states[:, 2].copy(),
            "R": states[:, 3].copy(),
            "R0_basic": self.basic_reproduction_number(),
        }
