"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

import numpy as np

from models.numerics import (
    merge_config,
    rk4_integrate,
    validate_non_negative,
    validate_population,
    validate_positive,
    validate_time,
)

# The PRD parameters are used when config is None.
DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,  # None -> N - E0 - I0 - R0
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    # Relative infectiousness of exposed (latent) individuals.
    # 0 -> exposed individuals are not infectious; 1 -> as infectious as I.
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model.

    dS/dt = -beta * S * (I + k*E) / N
    dE/dt = beta * S * (I + k*E) / N - sigma * E
    dI/dt = sigma * E - gamma * I
    dR/dt = gamma * I
    where k is the latent infectiousness factor.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = validate_positive("N", cfg["N"])
        self.beta = validate_non_negative("beta", cfg["beta"])
        self.sigma = validate_positive("sigma", cfg["sigma"])
        self.gamma = validate_positive("gamma", cfg["gamma"])
        self.latent_infectiousness = validate_non_negative(
            "latent_infectiousness", cfg["latent_infectiousness"])
        self.E0 = validate_non_negative("E0", cfg["E0"])
        self.I0 = validate_non_negative("I0", cfg["I0"])
        self.R0 = validate_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            cfg["S0"] = self.N - self.E0 - self.I0 - self.R0
        self.S0 = validate_non_negative("S0", cfg["S0"])
        validate_population(self.N, {"S0": self.S0, "E0": self.E0,
                                     "I0": self.I0, "R0": self.R0})
        self.days, self.dt = validate_time(cfg["days"], cfg["dt"])
        self.config = cfg

    def basic_reproduction_number(self):
        """Basic reproduction number including latent-period infectiousness.

        R0 = beta * (1/gamma + k/sigma); equals beta/gamma when k = 0.
        """
        k = self.latent_infectiousness
        return self.beta * (1.0 / self.gamma + k / self.sigma)

    def _derivative(self, y):
        """Right-hand side of the SEIR equations."""
        S, E, I, _ = y
        force = self.beta * (I + self.latent_infectiousness * E) / self.N
        infections = force * S
        progression = self.sigma * E
        recoveries = self.gamma * I
        return np.array([-infections,
                         infections - progression,
                         progression - recoveries,
                         recoveries])

    def run_simulation(self):
        """Run the simulation and return daily arrays and the basic R0."""
        arr = rk4_integrate(self._derivative,
                            [self.S0, self.E0, self.I0, self.R0],
                            self.days, self.dt)
        return {
            "S": arr[:, 0].copy(),
            "E": arr[:, 1].copy(),
            "I": arr[:, 2].copy(),
            "R": arr[:, 3].copy(),
            "time": np.arange(arr.shape[0], dtype=float),
            "R0_basic": float(self.basic_reproduction_number()),
        }
