"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations:
    dS/dt = -beta * S * (I + k * E) / N
    dE/dt = beta * S * (I + k * E) / N - sigma * E
    dI/dt = sigma * E - gamma * I
    dR/dt = gamma * I

``k`` (config key ``latent_infectiousness``) is the relative infectiousness
during the incubation (latent) period; the default 0 reproduces the standard
model in which exposed individuals are not infectious.
"""

import math

import numpy as np

from models.base import Model, integrate_ode, resolve_susceptible
from validation import check_compartments, check_number, to_positive_int

# PRD parameters: N=10000, S0=N-1, E0=0, I0=1, R0=0.
DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": 9999.0,
    "E0": 0.0,
    "I0": 1.0,
    "R0": 0.0,
    "days": 160,
    "dt": 0.1,
    "latent_infectiousness": 0.0,
}


def _as_population(value):
    """Return the population as int when it is a whole number, else float."""
    fval = check_number("N", value, 0.0, strict_minimum=True)
    if fval.is_integer():
        return int(fval)
    return fval


class SEIRModel(Model):
    """SEIR epidemic model with optional latent-period infectiousness.

    Attributes:
        N: total population (int when whole).
        beta: transmission rate.
        sigma: incubation-to-infection rate (also exposed as ``incubationRate``).
        gamma: recovery rate.
        basicReproductionNumber: beta / gamma (inf when gamma is 0).
    """

    def __init__(self, config=None):
        user_config = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user_config}
        # When S0 is not given explicitly, derive it so that the initial
        # state sums to N (this matches S0 = N - 1 for the PRD defaults).
        if "S0" not in user_config:
            cfg["S0"] = None
        days = to_positive_int(cfg["days"], "days")
        super().__init__("SEIR", days, cfg["dt"])
        self.N = _as_population(cfg["N"])
        self.beta = check_number("beta", cfg["beta"], 0.0)
        self.sigma = check_number("sigma", cfg["sigma"], 0.0)
        self.gamma = check_number("gamma", cfg["gamma"], 0.0)
        self.E0 = check_number("E0", cfg["E0"], 0.0)
        self.I0 = check_number("I0", cfg["I0"], 0.0)
        self.R0_initial = check_number("R0", cfg["R0"], 0.0)
        self.latent_infectiousness = check_number(
            "latent_infectiousness", cfg["latent_infectiousness"], 0.0
        )
        self.S0 = resolve_susceptible(
            self.N,
            cfg["S0"],
            {"E": self.E0, "I": self.I0, "R": self.R0_initial},
        )
        check_compartments(
            self.N,
            {"S": self.S0, "E": self.E0, "I": self.I0, "R": self.R0_initial},
        )
        self.dt = self.timeStep
        # Domain-model aliases.
        self.incubationRate = self.sigma
        if self.gamma > 0:
            self.basicReproductionNumber = float(self.beta / self.gamma)
        else:
            self.basicReproductionNumber = math.inf

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with keys "S", "E", "I", "R" and "time" (integer arrays of
            day indices; compartments have one value per day from day 0 to
            days) and "R0_basic" (beta / gamma).
        """

        def deriv(_t, y):
            s, e, i, _r = y
            force = self.beta * s * (i + self.latent_infectiousness * e) / self.N
            return np.array(
                [
                    -force,
                    force - self.sigma * e,
                    self.sigma * e - self.gamma * i,
                    self.gamma * i,
                ]
            )

        out = integrate_ode(
            deriv,
            [self.S0, self.E0, self.I0, self.R0_initial],
            self.simulationDays,
            self.dt,
        )
        out = np.clip(out, 0.0, None)
        return {
            "S": out[:, 0],
            "E": out[:, 1],
            "I": out[:, 2],
            "R": out[:, 3],
            "time": np.arange(self.simulationDays + 1, dtype=int),
            "R0_basic": self.basicReproductionNumber,
        }
