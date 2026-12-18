"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (contact rate r, transmission rate beta):
    force = beta * r * (I + w * E) / N     (w = latent_transmission, default 0)
    dS/dt = -force * S
    dE/dt =  force * S - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta * r / gamma.
"""
import numpy as np

from models.integrators import rk4_integrate
from models.validation import (
    as_finite_float,
    check_initial_conditions,
    check_non_negative,
    check_population,
    check_rate,
    check_time_parameters,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_transmission": 0.0,
}


class SEIRModel:
    """SEIR epidemic model.

    If ``S0`` is not supplied it is derived as ``N - E0 - I0 - R0`` (which gives
    S0 = N - 1 for the PRD default configuration).
    """

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        self.config = cfg
        self.N = check_population(cfg["N"])
        self.beta = check_rate("transmission rate beta", cfg["beta"])
        self.sigma = check_rate("incubation-to-infection rate sigma", cfg["sigma"])
        self.r = check_non_negative("contact rate r", cfg["r"])
        self.latent_transmission = check_non_negative(
            "latent-period infectiousness weight", cfg["latent_transmission"]
        )

        gamma_raw = as_finite_float("recovery rate gamma", cfg["gamma"])
        if gamma_raw < 0:
            raise ValueError(f"recovery rate gamma must be non-negative, got {gamma_raw}")
        if gamma_raw == 0:
            raise ValueError(
                "recovery rate gamma = 0 is not allowed: R0 = beta*r/gamma is undefined"
            )
        self.gamma = check_rate("recovery rate gamma", gamma_raw)

        self.E0 = check_non_negative("initial exposed E0", cfg["E0"])
        self.I0 = check_non_negative("initial infected I0", cfg["I0"])
        self.R0 = check_non_negative("initial recovered R0", cfg["R0"])
        if "S0" in user:
            self.S0 = check_non_negative("initial susceptible S0", user["S0"])
        else:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        check_initial_conditions(
            self.N, S0=self.S0, E0=self.E0, I0=self.I0, R0=self.R0
        )
        self.days, self.steps_per_day = check_time_parameters(cfg["days"], cfg["dt"])
        self.dt = float(cfg["dt"])
        self.R0_basic = self.beta * self.r / self.gamma

    def _derivative(self, y):
        """Right-hand side of the SEIR equations."""
        susceptible, exposed, infected, _ = y
        force = self.beta * self.r * (infected + self.latent_transmission * exposed) / self.N
        new_exposed = force * susceptible
        return np.array(
            [
                -new_exposed,
                new_exposed - self.sigma * exposed,
                self.sigma * exposed - self.gamma * infected,
                self.gamma * infected,
            ]
        )

    def run_simulation(self):
        """Simulate and return daily arrays and the basic reproduction number.

        Returns
        -------
        dict
            "time", "S", "E", "I", "R" numpy arrays and "R0_basic" (float).
        """
        y0 = [self.S0, self.E0, self.I0, self.R0]
        traj = rk4_integrate(self._derivative, y0, self.days, self.steps_per_day)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "R0_basic": float(self.R0_basic),
        }
