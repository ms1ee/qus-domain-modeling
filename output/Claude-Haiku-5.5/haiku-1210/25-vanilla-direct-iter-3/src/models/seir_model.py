"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (contact rate r, per-contact transmission beta):
    dS/dt = -beta*r*S*(I + k*E)/N
    dE/dt =  beta*r*S*(I + k*E)/N - sigma*E
    dI/dt =  sigma*E - gamma*I
    dR/dt =  gamma*I

``k`` (config key ``latent_infectivity``, default 0) is the relative
infectiousness of exposed individuals during the incubation period.
Basic reproduction number: R0 = beta*r/gamma.
"""

import numpy as np

from models.numerics import rk4_integrate
from validation import (
    MAX_RATE,
    check_finite,
    check_initial_conditions,
    check_non_negative,
    check_population,
    check_positive,
    check_probability,
    check_time_parameters,
    merge_config,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_infectivity": 0.0,
}


def seir_derivatives(y, beta_eff, sigma, gamma, N, latent_infectivity=0.0):
    """Right-hand side of the SEIR model; ``beta_eff`` is beta*r."""
    S, E, I, R = y[0], y[1], y[2], y[3]
    infection = beta_eff * S * (I + latent_infectivity * E) / N
    dS = -infection
    dE = infection - sigma * E
    dI = sigma * E - gamma * I
    dR = gamma * I
    return np.array([dS, dE, dI, dR])


class SEIRModel:
    """SEIR model simulation.

    ``config=None`` uses the PRD parameters: N=10000, S0=N-1, E0=0, I0=1, R0=0.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_population(cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"], upper=MAX_RATE)
        self.sigma = check_positive("sigma", cfg["sigma"], upper=MAX_RATE)
        gamma = check_finite("gamma", cfg["gamma"])
        if gamma == 0:
            raise ValueError(
                "Parameter 'gamma' is 0: R0 = beta*r/gamma would divide by zero. "
                "Use a recovery rate gamma > 0."
            )
        self.gamma = check_positive("gamma", gamma, upper=MAX_RATE)
        self.r = check_non_negative("r", cfg["r"], upper=MAX_RATE)
        self.latent_infectivity = check_probability("latent_infectivity", cfg["latent_infectivity"])
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        check_initial_conditions(
            self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0}
        )
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])
        self.beta_eff = self.beta * self.r
        self.R0_basic = self.beta_eff / self.gamma

    def run_simulation(self):
        """Run the simulation; returns daily arrays and the basic reproduction number."""
        traj = rk4_integrate(
            lambda y: seir_derivatives(
                y, self.beta_eff, self.sigma, self.gamma, self.N, self.latent_infectivity
            ),
            [self.S0, self.E0, self.I0, self.R0],
            self.days,
            self.dt,
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "R0_basic": float(self.R0_basic),
        }
