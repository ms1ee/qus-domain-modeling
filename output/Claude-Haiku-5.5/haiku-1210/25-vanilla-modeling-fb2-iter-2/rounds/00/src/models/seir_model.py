"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model.

Force of infection: lambda = beta * r * (I + eps * E) / N, where r is the
contact rate and eps (``latent_infectiousness``, default 0) is the relative
infectiousness of exposed (latent) individuals. The PRD baseline has eps = 0.
Basic reproduction number: R0 = beta * r / gamma.
"""

import numpy as np

from models.base import ValidationCollector, is_number, raise_for_issues, rk4_integrate

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,        # None -> derived as N - E0 - I0 - R0 (= N-1 by default)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_infectiousness": 0.0,
}


def resolve_seir_config(config=None):
    """Merge a user configuration with defaults and derive S0 when absent."""
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(config or {})
    if cfg["S0"] is None and all(is_number(cfg[k]) for k in ("N", "E0", "I0", "R0")):
        cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
    return cfg


def validate_seir_config(cfg):
    """Return the list of parameter anomalies in ``cfg``."""
    v = ValidationCollector()
    v.check_population(cfg["N"])
    for name in ("beta", "sigma", "r"):
        v.check_non_negative(name, cfg[name])
    gamma_ok = v.check_non_negative("gamma", cfg["gamma"])
    if gamma_ok and cfg["gamma"] == 0:
        v.add("gamma", ValidationCollector.DIVISION,
              "gamma=0 makes R0 = beta*r/gamma divide by zero; gamma must be > 0")
    v.check_in_range("latent_infectiousness", cfg["latent_infectiousness"], 0.0, 1.0)
    if cfg["S0"] is None:
        v.add("S0", ValidationCollector.INITIAL,
              "S0 is missing and cannot be derived from N, E0, I0 and R0")
    else:
        v.check_compartments(cfg["N"], {"S0": cfg["S0"], "E0": cfg["E0"],
                                        "I0": cfg["I0"], "R0": cfg["R0"]})
    v.check_time(cfg["days"], cfg["dt"])
    return v.issues


class SEIRModel:
    """Deterministic SEIR model integrated with RK4."""

    def __init__(self, config=None):
        cfg = resolve_seir_config(config)
        raise_for_issues(validate_seir_config(cfg), "SEIR")
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.latent_infectiousness = float(cfg["latent_infectiousness"])

    @property
    def basic_reproduction_number(self):
        """R0 = beta * r / gamma."""
        return self.beta * self.r / self.gamma

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with numpy arrays "S", "E", "I", "R", "time", and the float
            "R0_basic" (basic reproduction number).
        """
        population = float(self.N)
        contact_beta = self.beta * self.r
        sigma, gamma = self.sigma, self.gamma
        eps = self.latent_infectiousness

        def deriv(_t, y):
            S, E, I, _R = y
            force = contact_beta * S * (I + eps * E) / population
            return np.array([
                -force,
                force - sigma * E,
                sigma * E - gamma * I,
                gamma * I,
            ])

        traj = rk4_integrate(deriv, [self.S0, self.E0, self.I0, self.R0],
                             self.days, self.dt)
        return {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": np.arange(self.days + 1),
            "R0_basic": float(self.basic_reproduction_number),
        }
