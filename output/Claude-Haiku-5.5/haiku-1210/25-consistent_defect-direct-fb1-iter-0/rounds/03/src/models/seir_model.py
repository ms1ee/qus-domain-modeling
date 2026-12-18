"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

import numpy as np

from .common import (
    check_non_negative,
    check_population,
    check_positive,
    check_time_parameters,
    merge_config,
    rk4_integrate,
    safe_ratio,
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
    "dt": 1.0,
    # Relative infectiousness of exposed (latent) individuals; 0 means
    # only infectious individuals transmit the disease.
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model with force of infection beta * r * S * (I + k * E) / N.

    If ``config`` is None the PRD parameters are used (N=10000, S0=N-1, E0=0,
    I0=1, R0=0). If S0 is not given it defaults to N - E0 - I0 - R0.
    """

    def __init__(self, config=None):
        user_cfg = dict(config) if config else {}
        cfg = merge_config(DEFAULT_CONFIG, user_cfg)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.r = check_non_negative("r", cfg["r"])
        self.latent_infectiousness = check_non_negative(
            "latent_infectiousness", cfg["latent_infectiousness"]
        )
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0_init = check_non_negative("R0", cfg["R0"])
        if "S0" in user_cfg:
            self.S0 = check_non_negative("S0", user_cfg["S0"])
        else:
            self.S0 = self.N - self.E0 - self.I0 - self.R0_init
        check_population(self.N, S=self.S0, E=self.E0, I=self.I0, R=self.R0_init)
        self.days, self.dt = check_time_parameters(cfg["days"], cfg["dt"])

    @property
    def R0_basic(self) -> float:
        """Basic reproduction number r * beta / gamma (inf if gamma = 0)."""
        return safe_ratio(self.beta * self.r, self.gamma)

    def _deriv(self, y):
        """Right-hand side of the SEIR system."""
        S, E, I, _ = y
        force = self.beta * self.r * S * (I + self.latent_infectiousness * E) / self.N
        return np.array([
            -force,
            force - self.sigma * E,
            self.sigma * E - self.gamma * I,
            self.gamma * I,
        ])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns
        -------
        dict with numpy arrays "S", "E", "I", "R", "time" (one value per day),
        and "R0_basic" (float).
        """
        out = rk4_integrate(
            self._deriv, [self.S0, self.E0, self.I0, self.R0_init], self.days, self.dt
        )
        return {
            "S": out[:, 0].copy(),
            "E": out[:, 1].copy(),
            "I": out[:, 2].copy(),
            "R": out[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.R0_basic),
        }
