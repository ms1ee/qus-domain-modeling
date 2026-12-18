"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model."""

from __future__ import annotations

import numpy as np

from models.common import (
    check_days,
    check_non_negative,
    check_positive,
    merge_config,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 1.0,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model with optional infectiousness during the incubation (latent) period.

    Infection term: beta * r * S * (I + eps * E) / N, where eps is
    ``latent_infectiousness`` (0 reproduces the classic SEIR model).

    Config keys: N, beta, sigma, gamma, r, S0, E0, I0, R0, days, dt,
    latent_infectiousness. ``S0`` defaults to N - E0 - I0 - R0.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = int(check_positive("N", cfg["N"]))
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.r = check_non_negative("r", cfg["r"])
        self.latent_infectiousness = check_non_negative(
            "latent_infectiousness", cfg["latent_infectiousness"]
        )
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = float(self.N) - self.E0 - self.I0 - self.R0
        else:
            self.S0 = check_non_negative("S0", cfg["S0"])
        if self.S0 < 0:
            raise ValueError("initial susceptible count would be negative")
        if abs(self.S0 + self.E0 + self.I0 + self.R0 - self.N) > 1e-6:
            raise ValueError("S0 + E0 + I0 + R0 must equal N")
        self.days = check_days(cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        eps = self.latent_infectiousness
        # Next-generation basic reproduction number.
        self.basic_reproduction_number = self.beta * self.r * (eps / self.sigma + 1.0 / self.gamma)

    def run_simulation(self) -> dict:
        """Integrate the model.

        Returns:
            dict with numpy arrays "S", "E", "I", "R", "time" (one value per day),
            and "R0_basic" (float basic reproduction number).
        """
        n_pop = float(self.N)
        k = self.beta * self.r
        eps = self.latent_infectiousness
        sigma, gamma = self.sigma, self.gamma

        def rhs(y):
            s, e, i, _ = y
            new = k * s * (i + eps * e) / n_pop
            return np.array([-new, new - sigma * e, sigma * e - gamma * i, gamma * i])

        traj = rk4_integrate(rhs, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt)
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
