"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations::

    force = beta * r * (I + f * E) / N        (f = latent_infectious_factor)
    dS/dt = -force * S
    dE/dt =  force * S - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

With ``latent_infectious_factor = 0`` exposed individuals are not infectious.
"""

import numpy as np

from .common import (
    basic_reproduction_number,
    check_days,
    check_dt,
    check_nonnegative,
    check_population,
    integrate_rk4,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,       # None -> N - E0 - I0 - R0 (PRD default: S0 = N - 1)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectious_factor": 0.0,
}


class SEIRModel:
    """SEIR epidemic model integrated with RK4 over a daily time grid."""

    def __init__(self, config=None):
        """Create the model. Invalid parameters raise ``ValueError``."""
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg

        self.N = check_positive_population(cfg["N"])
        e0 = cfg["E0"]
        i0 = cfg["I0"]
        r0 = cfg["R0"]
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - e0 - i0 - r0
        _, initial = check_population(self.N, {"S0": s0, "E0": e0, "I0": i0, "R0": r0})
        self.S0 = initial["S0"]
        self.E0 = initial["E0"]
        self.I0 = initial["I0"]
        self.R0 = initial["R0"]

        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.r = check_nonnegative("r", cfg["r"])
        self.latent_infectious_factor = check_nonnegative(
            "latent_infectious_factor", cfg["latent_infectious_factor"]
        )
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"time"`` numpy arrays and
            ``"R0_basic"`` (float, beta*r/gamma).
        """
        beta_eff = self.beta * self.r
        population = self.N
        sigma, gamma = self.sigma, self.gamma
        factor = self.latent_infectious_factor

        def derivative(y):
            s_val, e_val, i_val, _r_val = y
            force = beta_eff * (i_val + factor * e_val) / population
            new_exposed = force * s_val
            return np.array([
                -new_exposed,
                new_exposed - sigma * e_val,
                sigma * e_val - gamma * i_val,
                gamma * i_val,
            ])

        result = integrate_rk4(
            derivative, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "S": result[:, 0].copy(),
            "E": result[:, 1].copy(),
            "I": result[:, 2].copy(),
            "R": result[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(basic_reproduction_number(beta_eff, gamma)),
        }


def check_positive_population(value):
    """Validate N for the SEIR model (positive, finite)."""
    from .common import check_positive

    return check_positive("N (total population)", value)
