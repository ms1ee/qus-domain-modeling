"""SEIR (Susceptible-Exposed-Infectious-Recovered) model.

Equations (k = beta * r, lambda = k * S * (I + epsilon * E) / N)::

    dS/dt = -lambda
    dE/dt =  lambda - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``epsilon`` (default 0) is the relative infectiousness of exposed individuals
during the incubation period; epsilon = 0 gives the standard SEIR model.
The basic reproduction number reported is R0 = beta * r / gamma.
"""

from __future__ import annotations

import numpy as np

from models.integrator import rk4_integrate
from models.validation import (check_initial_conditions, check_population,
                               check_rate, check_time, to_float)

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
    "epsilon": 0.0,
}


class SEIRModel:
    """SEIR model with optional infectiousness during the latent period.

    Configuration keys: N, beta, sigma, gamma, r, S0, E0, I0, R0, days, dt,
    epsilon.  If ``S0`` is not given it is derived as ``N - E0 - I0 - R0``.
    """

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        self.config = cfg
        self.N = check_population(cfg["N"])
        self.beta = check_rate("beta", cfg["beta"])
        self.sigma = check_rate("sigma", cfg["sigma"])
        self.gamma = check_rate("gamma", cfg["gamma"])
        self.r = check_rate("r", cfg["r"])
        self.epsilon = check_rate("epsilon", cfg["epsilon"])
        e0 = to_float("E0", cfg["E0"])
        i0 = to_float("I0", cfg["I0"])
        r0 = to_float("R0", cfg["R0"])
        if "S0" in user:
            s0 = to_float("S0", user["S0"])
        else:
            s0 = self.N - e0 - i0 - r0
        init = check_initial_conditions(self.N, {"S0": s0, "E0": e0, "I0": i0, "R0": r0})
        self.S0 = init["S0"]
        self.E0 = init["E0"]
        self.I0 = init["I0"]
        self.R0_init = init["R0"]
        self.days, self.dt = check_time(cfg["days"], cfg["dt"])

    def basic_reproduction_number(self) -> float:
        """Return R0 = beta * r / gamma (infinite when gamma = 0)."""
        if self.gamma == 0:
            return float("inf")
        return self.beta * self.r / self.gamma

    def run_simulation(self) -> dict:
        """Integrate the model.

        Returns
        -------
        dict
            Keys ``S``, ``E``, ``I``, ``R``, ``time`` (numpy arrays, one value
            per day from day 0 to ``days``) and ``R0_basic`` (float).
        """
        N, beta, sigma, gamma = self.N, self.beta, self.sigma, self.gamma
        k = beta * self.r
        eps = self.epsilon

        def deriv(y: np.ndarray) -> np.ndarray:
            s, e, i, _ = y
            infection = k * s * (i + eps * e) / N
            return np.array([
                -infection,
                infection - sigma * e,
                sigma * e - gamma * i,
                gamma * i,
            ])

        traj = rk4_integrate(deriv, [self.S0, self.E0, self.I0, self.R0_init],
                             self.days, self.dt)
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number()),
        }
