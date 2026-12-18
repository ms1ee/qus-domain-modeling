"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

dS/dt = -beta * r * S * (I + eps * E) / N
dE/dt =  beta * r * S * (I + eps * E) / N - sigma * E
dI/dt =  sigma * E - gamma * I
dR/dt =  gamma * I

eps (``latent_infectiousness``) is the relative infectiousness of exposed
individuals during the latent period; eps = 0 gives the standard SEIR model.
"""

import numpy as np

from .common import check_days, check_number, check_population, rk4_integrate

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,      # None -> N - E0 - I0 - R0 (= N - 1 by default)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 0.1,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """Deterministic SEIR model integrated with fixed-step RK4."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = check_number("N", cfg["N"], allow_zero=False)
        self.beta = check_number("beta", cfg["beta"])
        self.sigma = check_number("sigma", cfg["sigma"], allow_zero=False)
        self.gamma = check_number("gamma", cfg["gamma"], allow_zero=False)
        self.r = check_number("r", cfg["r"])
        self.latent_infectiousness = check_number(
            "latent_infectiousness", cfg["latent_infectiousness"]
        )
        self.E0 = check_number("E0", cfg["E0"])
        self.I0 = check_number("I0", cfg["I0"])
        self.R_initial = check_number("R0", cfg["R0"])
        if cfg.get("S0") is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R_initial
        else:
            self.S0 = check_number("S0", cfg["S0"])
        self.days = check_days(cfg["days"])
        self.dt = check_number("dt", cfg["dt"], allow_zero=False)
        check_population(
            self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R_initial}
        )
        # Basic reproduction number including transmission during the latent period.
        self.R0_basic = self.beta * self.r * (
            self.latent_infectiousness / self.sigma + 1.0 / self.gamma
        )

    def _derivatives(self, y):
        """Right-hand side of the SEIR system for state y = [S, E, I, R]."""
        susceptible, exposed, infected, _ = y
        force = self.beta * self.r * susceptible * (
            infected + self.latent_infectiousness * exposed
        ) / self.N
        progression = self.sigma * exposed
        recovery = self.gamma * infected
        return np.array([-force, force - progression, progression - recovery, recovery])

    def run_simulation(self):
        """Return 'time', 'S', 'E', 'I', 'R' arrays and the float 'R0_basic'."""
        trajectory = rk4_integrate(
            self._derivatives,
            [self.S0, self.E0, self.I0, self.R_initial],
            self.days,
            self.dt,
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "R0_basic": float(self.R0_basic),
        }
