"""Susceptible-Infectious (SI) model.

Equations (contact-rate form)::

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from .common import check_days, check_dt, check_nonnegative, check_population, integrate_rk4

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI epidemic model integrated with RK4 over a daily time grid."""

    def __init__(self, config=None):
        """Create the model. Invalid parameters raise ``ValueError``."""
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg
        self.N, initial = check_population(cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"]})
        self.S0 = initial["S0"]
        self.I0 = initial["I0"]
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.r = check_nonnegative("r", cfg["r"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            ``"S"`` and ``"I"``: numpy arrays with one value per day (day 0 to days).
        """
        contact = self.beta * self.r
        population = self.N

        def derivative(y):
            s_val, i_val = y
            infection = contact * s_val * i_val / population
            return np.array([-infection, infection])

        result = integrate_rk4(derivative, [self.S0, self.I0], self.days, self.dt)
        return {"S": result[:, 0].copy(), "I": result[:, 1].copy()}
