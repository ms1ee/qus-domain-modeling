"""SI (Susceptible-Infectious) epidemic model."""

import numpy as np

from .common import (
    collect_initial_conditions,
    collect_population,
    collect_rate,
    collect_time,
    integrate_daily,
    is_real_number,
    raise_on_errors,
)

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
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N.

    Args:
        config: optional dict overriding DEFAULT_CONFIG. If S0 is omitted it is
            set to N - I0.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
            if "S0" not in config and is_real_number(cfg["N"]) and is_real_number(cfg["I0"]):
                cfg["S0"] = cfg["N"] - cfg["I0"]
        errors = []
        N = collect_population(cfg["N"], errors)
        beta = collect_rate("transmission rate beta", cfg["beta"], errors)
        r = collect_rate("contact rate r", cfg["r"], errors)
        init = collect_initial_conditions(N, {"S0": cfg["S0"], "I0": cfg["I0"]}, errors)
        days, dt = collect_time(cfg["days"], cfg["dt"], errors)
        raise_on_errors("SI", errors)

        self.N = N
        self.beta = beta
        self.r = r
        self.S0 = init["S0"]
        self.I0 = init["I0"]
        self.days = days
        self.dt = dt

    def _derivatives(self, y):
        """Right-hand side of the SI equations."""
        S, I = y
        new_infections = self.beta * self.r * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with "S" and "I" numpy arrays, one value per day (day 0..days).
        """
        traj = integrate_daily(self._derivatives, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
