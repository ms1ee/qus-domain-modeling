"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

import numpy as np

from models.numerics import integrate
from models.validation import check_model_config, reproduction_number

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
    "S0": None,  # None -> N - E0 - I0 - R0 (S0 = N-1 with the default E0, I0, R0)
    "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
}


class SEIRModel:
    """
    SEIR model with force of infection beta * r * S * I / N.

    dS = -c*S*I/N,  dE = c*S*I/N - sigma*E,  dI = sigma*E - gamma*I,  dR = gamma*I
    with c = beta * r (beta: transmission probability per contact, r: contact rate).
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        if cfg.get("S0") is None:
            try:
                cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
            except TypeError:
                cfg["S0"] = None  # reported as an invalid initial condition below
        errors = check_model_config(cfg, ("beta", "sigma", "gamma", "r"),
                                    ("S0", "E0", "I0", "R0"))
        if errors:
            raise ValueError("Invalid SEIR model parameters: " + "; ".join(errors))
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])

    def basic_reproduction_number(self):
        """R0 = beta * r / gamma (safe when gamma = 0)."""
        return reproduction_number(self.beta * self.r, self.gamma)

    def run_simulation(self):
        """Integrate the SEIR system and return daily arrays plus R0_basic."""
        N, sigma, gamma = self.N, self.sigma, self.gamma
        coeff = self.beta * self.r

        def rhs(y):
            s, e, i, _ = y
            new_exposed = coeff * s * i / N
            return np.array([
                -new_exposed,
                new_exposed - sigma * e,
                sigma * e - gamma * i,
                gamma * i,
            ])

        result = integrate(rhs, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt)
        return {
            "S": result[:, 0],
            "E": result[:, 1],
            "I": result[:, 2],
            "R": result[:, 3],
            "time": np.arange(self.days + 1),
            "R0_basic": self.basic_reproduction_number(),
        }
