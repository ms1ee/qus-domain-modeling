"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

import numpy as np

from models.numerics import (check_nonnegative, check_population_total,
                             check_positive, integrate_rk4, merge_config,
                             validate_days)

# PRD parameters: N=10000, S0=N-1, E0=0, I0=1, R0=0, beta=0.03, sigma=0.1, gamma=0.1, 160 days.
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
    # Relative infectiousness of exposed individuals (0 = not infectious while latent).
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model.

    dS = -beta*S*(I + eps*E)/N
    dE = beta*S*(I + eps*E)/N - sigma*E
    dI = sigma*E - gamma*I
    dR = gamma*I
    where eps is ``latent_infectiousness``.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - self.E0 - self.I0 - self.R0
        self.S0 = check_nonnegative("S0", s0)
        check_population_total(self.S0 + self.E0 + self.I0 + self.R0, self.N,
                               "SEIR initial state")
        self.latent_infectiousness = check_nonnegative(
            "latent_infectiousness", cfg["latent_infectiousness"])
        self.days = validate_days(cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma

    def run_simulation(self):
        """Integrate the SEIR equations; returns time, S, E, I, R and R0_basic."""
        def deriv(y):
            s, e, i, _ = y
            force = self.beta * s * (i + self.latent_infectiousness * e) / self.N
            progression = self.sigma * e
            recovery = self.gamma * i
            return np.array([-force, force - progression, progression - recovery, recovery])

        traj = integrate_rk4(deriv, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "R0_basic": float(self.basic_reproduction_number),
        }
