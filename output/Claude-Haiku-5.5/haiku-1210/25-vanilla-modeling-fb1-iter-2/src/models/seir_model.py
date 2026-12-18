"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (force of infection lambda = beta * r * (I + eps * E) / N, eps = 1 when
infectious during the latent period, else 0):
    dS/dt = -lambda * S
    dE/dt =  lambda * S - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta * r / gamma.
"""
import numpy as np

from models.base_model import InfectiousDiseaseModel, merge_config
from numerics import rk4_integrate, sample_daily
from validation import (
    check_initial_conditions,
    check_non_negative,
    check_population,
    check_time_parameters,
    is_real,
    raise_if_invalid,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,          # None -> N - E0 - I0 - R0 (PRD: N-1 with E0=0, I0=1, R0=0)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "infectious_during_latent": False,
}


def validate_seir_config(cfg):
    """Return a list of validation error messages for an SEIR configuration."""
    errors = []
    check_population(cfg["N"], errors)
    for key in ("beta", "sigma", "gamma", "r"):
        check_non_negative(key, cfg[key], errors)
    if is_real(cfg["sigma"]) and cfg["sigma"] == 0:
        errors.append("invalid parameter: sigma=0 implies an infinite latent period; sigma must be > 0")
    if is_real(cfg["gamma"]) and cfg["gamma"] == 0:
        errors.append("invalid parameter: gamma=0 makes R0 = beta*r/gamma undefined; gamma must be > 0")
    if not isinstance(cfg["infectious_during_latent"], bool):
        errors.append("invalid type: infectious_during_latent must be a boolean")
    check_initial_conditions(
        cfg["N"],
        {"S0": cfg["S0"], "E0": cfg["E0"], "I0": cfg["I0"], "R0 (initial recovered)": cfg["R0"]},
        errors,
    )
    check_time_parameters(cfg["days"], cfg["dt"], errors)
    return errors


class SEIRModel(InfectiousDiseaseModel):
    """Deterministic SEIR model integrated with RK4."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        if cfg["S0"] is None and all(is_real(cfg[k]) for k in ("N", "E0", "I0", "R0")):
            cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
        raise_if_invalid(validate_seir_config(cfg), "SEIR model")
        super().__init__("SEIR", int(cfg["N"]), int(cfg["days"]))
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.initial_recovered = float(cfg["R0"])
        self.infectious_during_latent = bool(cfg["infectious_during_latent"])
        self.dt = float(cfg["dt"])
        self.config = cfg

    @property
    def basic_reproduction_number(self):
        """R0 = beta * r / gamma (guarded against gamma = 0)."""
        if self.gamma <= 0:
            raise ValueError("cannot compute R0 = beta*r/gamma: gamma must be > 0 (got 0)")
        return self.beta * self.r / self.gamma

    def run_simulation(self):
        """Return {"time", "S", "E", "I", "R", "R0_basic"} for the SEIR model."""
        raise_if_invalid(validate_seir_config(self.config), "SEIR model")
        N = float(self.N)
        eps = 1.0 if self.infectious_during_latent else 0.0
        contact_transmission = self.beta * self.r

        def rhs(_t, y):
            s, e, i, rec = y
            force = contact_transmission * (i + eps * e) / N
            new_infections = force * s
            return np.array([
                -new_infections,
                new_infections - self.sigma * e,
                self.sigma * e - self.gamma * i,
                self.gamma * i,
            ])

        y0 = [self.S0, self.E0, self.I0, self.initial_recovered]
        _, states = rk4_integrate(rhs, y0, self.simulation_days, self.dt)
        daily = sample_daily(states, self.dt, self.simulation_days)
        return {
            "time": np.arange(self.simulation_days + 1, dtype=float),
            "S": daily[:, 0],
            "E": daily[:, 1],
            "I": daily[:, 2],
            "R": daily[:, 3],
            "R0_basic": self.basic_reproduction_number,
        }
