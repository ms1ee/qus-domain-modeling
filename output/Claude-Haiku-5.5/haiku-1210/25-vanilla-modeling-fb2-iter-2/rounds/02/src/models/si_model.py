"""SI (Susceptible-Infectious) epidemic model without recovery.

Force of infection: rate = beta * r * S * I / N, where r is the contact rate.
"""

import numpy as np

from models.base import ValidationCollector, raise_for_issues, rk4_integrate

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


def resolve_si_config(config=None):
    """Merge a user configuration with the PRD defaults."""
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(config or {})
    return cfg


def validate_si_config(cfg):
    """Return the list of parameter anomalies in ``cfg``."""
    v = ValidationCollector()
    v.check_population(cfg["N"])
    v.check_non_negative("beta", cfg["beta"])
    v.check_non_negative("r", cfg["r"])
    v.check_compartments(cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"]})
    v.check_time(cfg["days"], cfg["dt"])
    return v.issues


class SIModel:
    """Deterministic SI model integrated with RK4."""

    def __init__(self, config=None):
        cfg = resolve_si_config(config)
        raise_for_issues(validate_si_config(cfg), "SI")
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with numpy arrays "S", "I" (one value per day, day 0..days)
            and "time" (day index).
        """
        rate = self.beta * self.r
        population = float(self.N)

        def deriv(_t, y):
            S, I = y
            new_infections = rate * S * I / population
            return np.array([-new_infections, new_infections])

        traj = rk4_integrate(deriv, [self.S0, self.I0], self.days, self.dt)
        return {
            "S": traj[:, 0],
            "I": traj[:, 1],
            "time": np.arange(self.days + 1),
        }
