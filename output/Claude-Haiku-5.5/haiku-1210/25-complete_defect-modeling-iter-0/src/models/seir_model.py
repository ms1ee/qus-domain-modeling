"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

    dS/dt = -beta * S * (I + k * E) / N
    dE/dt =  beta * S * (I + k * E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

k = latent_infectiousness when infectious_during_latent is True, else 0.
"""

from typing import Dict

import numpy as np

from models.common import check_days, check_number, integrate_ode, merge_config

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "infectious_during_latent": False,
    "latent_infectiousness": 0.5,
}


def seir_rhs(t, y, N, beta, sigma, gamma, latent_factor=0.0):
    """Right-hand side of the SEIR ODE system.

    latent_factor scales the infectiousness of exposed individuals.
    """
    susceptible, exposed, infectious, _recovered = y
    pressure = beta * susceptible * (infectious + latent_factor * exposed) / N
    progression = sigma * exposed
    recoveries = gamma * infectious
    return [-pressure, pressure - progression, progression - recoveries, recoveries]


class SEIRModel:
    """SEIR model with optional infectiousness during the latent period."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.sigma = check_number("sigma", cfg["sigma"], minimum=0, strict=True)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0, strict=True)
        self.E0 = check_number("E0", cfg["E0"], minimum=0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        self.initial_recovered = check_number("R0", cfg["R0"], minimum=0)
        initial_s = cfg["S0"]
        if initial_s is None:
            initial_s = self.N - self.E0 - self.I0 - self.initial_recovered
        self.S0 = check_number("S0", initial_s, minimum=0)
        self.days, self.dt = check_days(cfg["days"], cfg["dt"])
        self.infectious_during_latent = bool(cfg["infectious_during_latent"])
        self.latent_infectiousness = check_number(
            "latent_infectiousness", cfg["latent_infectiousness"], minimum=0, maximum=1)
        if self.S0 + self.E0 + self.I0 + self.initial_recovered > self.N + 1e-9:
            raise ValueError("initial compartments must not exceed N")
        self.basic_reproduction_number = self.beta / self.gamma

    @property
    def latent_factor(self) -> float:
        """Effective infectiousness of exposed individuals."""
        return self.latent_infectiousness if self.infectious_during_latent else 0.0

    def run_simulation(self) -> Dict[str, object]:
        """Integrate the model.

        Returns S, E, I, R and time arrays plus the float "R0_basic".
        """
        trajectory = integrate_ode(
            seir_rhs, [self.S0, self.E0, self.I0, self.initial_recovered],
            self.days, self.dt,
            args=(self.N, self.beta, self.sigma, self.gamma, self.latent_factor))
        return {
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
