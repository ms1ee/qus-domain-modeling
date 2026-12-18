"""SEIR (Susceptible-Exposed-Infectious-Recovered) compartmental model.

Force of infection uses the transmission rate beta and the contact rate r:
    lambda = beta * r * (I + eps * E) / N
    dS/dt = -lambda * S
    dE/dt =  lambda * S - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
eps (latent_infectiousness) is 0 when exposed individuals are not infectious
and 1 when they are as infectious as the infectious compartment.
"""

import numpy as np

from models.common import basic_reproduction_number, integrate_rk4, sample_daily
from models.parameter_validator import ParameterValidator, is_real

DEFAULT_PARAMETERS = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,                    # initial recovered count
    "days": 160,
    "dt": 0.1,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR epidemic model with optional infectiousness during the latent period."""

    def __init__(self, config=None):
        provided = dict(config or {})
        params = dict(DEFAULT_PARAMETERS)
        params.update(provided)
        if "S0" not in provided and all(is_real(params[k]) for k in ("N", "E0", "I0", "R0")):
            params["S0"] = params["N"] - params["E0"] - params["I0"] - params["R0"]

        self.N = params["N"]
        self.population = self.N
        self.beta = params["beta"]
        self.sigma = params["sigma"]
        self.gamma = params["gamma"]
        self.r = params["r"]
        self.contactRate = self.r
        self.initialS = params["S0"]
        self.initialE = params["E0"]
        self.initialI = params["I0"]
        self.initialR = params["R0"]
        self.days = params["days"]
        self.simulationDays = self.days
        self.dt = params["dt"]
        self.latent_infectiousness = params["latent_infectiousness"]
        self._validate()

    def _validate(self):
        """Raise ValueError if any parameter is anomalous."""
        errors = ParameterValidator().validate(
            "SEIR", self.N,
            {"beta": self.beta, "sigma": self.sigma, "gamma": self.gamma,
             "r": self.r, "latent_infectiousness": self.latent_infectiousness},
            {"S": self.initialS, "E": self.initialE, "I": self.initialI, "R": self.initialR},
            self.days, self.dt)
        ParameterValidator.raise_if_invalid("SEIR", errors)

    @property
    def R0_basic(self):
        """Basic reproduction number beta * r / gamma (inf when gamma = 0)."""
        return basic_reproduction_number(self.beta * self.r, self.gamma)

    def run_simulation(self):
        """Integrate the model.

        Returns
        -------
        dict with keys "S", "E", "I", "R", "time" (numpy arrays, one value per day)
        and "R0_basic" (float).
        """
        self._validate()
        k = self.beta * self.r / self.N
        sigma, gamma, eps, n_pop = self.sigma, self.gamma, self.latent_infectiousness, self.N

        def rhs(y):
            s, e, i, _r = y
            infection = k * s * (i + eps * e) * n_pop / n_pop
            return np.array([-infection,
                             infection - sigma * e,
                             sigma * e - gamma * i,
                             gamma * i])

        y0 = [self.initialS, self.initialE, self.initialI, self.initialR]
        trajectory, steps = integrate_rk4(rhs, y0, self.days, self.dt)
        daily = sample_daily(trajectory, self.days, steps)
        return {
            "S": daily[:, 0].copy(),
            "E": daily[:, 1].copy(),
            "I": daily[:, 2].copy(),
            "R": daily[:, 3].copy(),
            "time": np.arange(int(self.days) + 1),
            "R0_basic": float(self.R0_basic),
        }
