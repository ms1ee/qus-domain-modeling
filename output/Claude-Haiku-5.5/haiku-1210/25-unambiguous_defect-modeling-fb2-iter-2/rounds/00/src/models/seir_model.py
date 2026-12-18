"""Classic SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model."""

import numpy as np

from models.numerics import integrate_daily, merge_config, require_days, require_number

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,          # None -> N - E0 - I0 - R0
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 1.0,
    # Relative infectiousness of exposed (latent) individuals. 0 means the
    # latent period is non-infectious; 1 means exposed transmit like infectious.
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model.

    dS/dt = -beta*r*S*(I + k*E)/N
    dE/dt =  beta*r*S*(I + k*E)/N - sigma*E
    dI/dt =  sigma*E - gamma*I
    dR/dt =  gamma*I
    where k is ``latent_infectiousness``.
    """

    def __init__(self, config=None):
        self.config = merge_config(DEFAULT_CONFIG, config)
        for key, value in self.config.items():
            setattr(self, key, value)
        self.basic_reproduction_number = float("nan")

    def validate(self):
        """Check parameter validity and fill derived defaults.

        Raises:
            ValueError: for invalid rates, population or initial conditions.
        """
        self.N = require_number("N", self.N, 0, strict_min=True)
        self.beta = require_number("beta", self.beta, 0)
        self.sigma = require_number("sigma", self.sigma, 0)
        self.gamma = require_number("gamma", self.gamma, 0, strict_min=True)
        self.r = require_number("r", self.r, 0)
        self.E0 = require_number("E0", self.E0, 0)
        self.I0 = require_number("I0", self.I0, 0)
        self.R0 = require_number("R0", self.R0, 0)
        if self.S0 is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        self.S0 = require_number("S0", self.S0, 0)
        if self.S0 + self.E0 + self.I0 + self.R0 > self.N * (1 + 1e-9):
            raise ValueError("S0 + E0 + I0 + R0 must not exceed N")
        self.latent_infectiousness = require_number(
            "latent_infectiousness", self.latent_infectiousness, 0
        )
        self.days = require_days(self.days)
        self.dt = require_number("dt", self.dt, 0, strict_min=True)
        self.basic_reproduction_number = self.beta * self.r / self.gamma

    def run_simulation(self):
        """Integrate the model.

        Returns:
            dict with keys "S", "E", "I", "R" and "time" (numpy arrays, one
            value per day from day 0 to ``days``) and "R0_basic" (float).

        Raises:
            ValueError: if the parameters are invalid.
        """
        self.validate()
        N = self.N
        contact = self.beta * self.r
        kappa = self.latent_infectiousness
        sigma, gamma = self.sigma, self.gamma

        def rhs(y):
            S, E, I, R = y
            new_infections = contact * S * (I + kappa * E) / N
            return np.array([
                -new_infections,
                new_infections - sigma * E,
                sigma * E - gamma * I,
                gamma * I,
            ])

        trajectory = integrate_daily(
            rhs, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
