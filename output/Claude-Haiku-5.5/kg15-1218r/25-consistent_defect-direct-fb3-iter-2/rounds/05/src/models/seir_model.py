"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

import numpy as np

from models.base import (
    check_non_negative,
    check_population,
    check_time_parameters,
    check_upper_bound,
    derive_susceptible,
    merge_config,
    raise_if_errors,
    rk4_integrate,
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
    "dt": 1,
    "latent_infectivity": 0.0,
}


def validate_seir_config(cfg):
    """Return a list of parameter error messages (empty when valid)."""
    errors = []
    for name in ("beta", "sigma", "gamma", "r", "latent_infectivity"):
        check_non_negative(name, cfg[name], errors)
    check_upper_bound("latent_infectivity", cfg["latent_infectivity"], 1.0, errors)
    check_population(
        cfg["N"],
        {"S0": cfg["S0"], "E0": cfg["E0"], "I0": cfg["I0"], "R0": cfg["R0"]},
        errors,
    )
    check_time_parameters(cfg["days"], cfg["dt"], errors)
    return errors


class SEIRModel:
    """SEIR model with contact rate r and transmission rate beta.

    Force of infection: beta*r*S*(I + latent_infectivity*E)/N.
    latent_infectivity = 0 means exposed individuals are not infectious;
    a positive value makes the incubation period infectious.
    R0_basic = beta*r/gamma.
    """

    def __init__(self, config=None):
        user = config if config is not None else {}
        cfg = merge_config(DEFAULT_CONFIG, user)
        cfg = derive_susceptible(cfg, user, ["E0", "I0", "R0"])
        raise_if_errors(validate_seir_config(cfg), "SEIR")
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.sigma = cfg["sigma"]
        self.gamma = cfg["gamma"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = int(cfg["days"])
        self.dt = cfg["dt"]
        self.latent_infectivity = cfg["latent_infectivity"]
        self.warnings = []
        if self.gamma == 0:
            self.warnings.append("gamma=0: recovery is disabled; basic reproduction number is infinite")
            self.R0_basic = float("inf")
        else:
            self.R0_basic = self.beta * self.r / self.gamma

    def run_simulation(self):
        """Integrate the model; returns S, E, I, R, time and R0_basic."""
        population = self.N
        contact = self.beta * self.r
        sigma = self.sigma
        gamma = self.gamma
        eps = self.latent_infectivity

        def deriv(y):
            s, e, i, _ = y
            force = contact * s * (i + eps * e) / population
            return np.array([-force, force - sigma * e, sigma * e - gamma * i, gamma * i])

        traj = rk4_integrate(deriv, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "R0_basic": float(self.R0_basic),
        }
