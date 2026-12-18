"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

import numpy as np

from config import DEFAULT_PARAMS, merge_config
from models._integrator import rk4_integrate
from models.sir_model import basic_reproduction_number
from validation import ParameterValidator


class SEIRModel:
    """SEIR model with optional infectiousness during the latent period.

    dS = -beta*r*S*(I + eps*E)/N
    dE =  beta*r*S*(I + eps*E)/N - sigma*E
    dI =  sigma*E - gamma*I
    dR =  gamma*I

    eps = config["epsilon"] is the relative infectiousness of exposed people
    (0 reproduces the classic SEIR model).  Configuration keys: N, beta, sigma,
    gamma, r, S0, E0, I0, R0, days, dt, epsilon.
    """

    MODEL_TYPE = "SEIR"

    def __init__(self, config=None):
        self.config = merge_config(DEFAULT_PARAMS["SEIR"], config)
        ParameterValidator("SEIR_rules").validate(self.config, self.MODEL_TYPE)
        c = self.config
        self.N = int(c["N"])
        self.beta = float(c["beta"])
        self.sigma = float(c["sigma"])
        self.gamma = float(c["gamma"])
        self.r = float(c["r"])
        self.epsilon = float(c["epsilon"])
        self.S0 = int(c["S0"])
        self.E0 = int(c["E0"])
        self.I0 = int(c["I0"])
        self.R_init = int(c["R0"])
        self.days = int(c["days"])
        self.dt = float(c["dt"])

    def _derivatives(self, y):
        S, E, I, R = y
        force = self.beta * self.r * S * (I + self.epsilon * E) / self.N
        progression = self.sigma * E
        recovery = self.gamma * I
        return np.array([-force, force - progression, progression - recovery, recovery])

    def run_simulation(self):
        """Integrate the model.

        Returns a dict with "time", "S", "E", "I", "R" arrays (length days + 1)
        and "R0_basic", the basic reproduction number beta*r/gamma.
        """
        states = rk4_integrate(
            self._derivatives,
            [self.S0, self.E0, self.I0, self.R_init],
            self.days,
            self.dt,
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": states[:, 0],
            "E": states[:, 1],
            "I": states[:, 2],
            "R": states[:, 3],
            "R0_basic": basic_reproduction_number(self.beta * self.r, self.gamma),
        }
