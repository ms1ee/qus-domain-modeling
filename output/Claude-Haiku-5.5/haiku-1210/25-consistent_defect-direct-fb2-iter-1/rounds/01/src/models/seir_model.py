"""SEIR (Susceptible-Exposed-Infectious-Recovered) model."""

from __future__ import annotations

import numpy as np

from models._integrators import euler_daily
from models._validation import (
    check_initial_conditions,
    check_number,
    check_time_parameters,
    is_real_number,
    raise_if_errors,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "S0": None,        # defaults to N - E0 - I0 - R0 (= N-1 with the PRD values)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "days": 160,
    "dt": 1.0,
    # Fraction of the transmission force carried by exposed individuals.
    # 0 means the incubation period is non-infectious (standard SEIR).
    "latent_infectiousness": 0.0,
}


def _resolve_config(config) -> dict:
    cfg = dict(DEFAULT_CONFIG)
    if config:
        cfg.update(config)
    if cfg.get("S0") is None and all(
        is_real_number(cfg[k]) for k in ("N", "E0", "I0", "R0")
    ):
        cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
    return cfg


def validate_seir_config(cfg: dict) -> list:
    """Return a list of parameter problems (empty if the configuration is valid)."""
    errors: list = []
    n_ok = check_number("Population N", cfg["N"], errors, positive=True)
    for name in ("beta", "sigma", "gamma", "r"):
        check_number(name, cfg[name], errors, nonnegative=True)
    check_number("latent_infectiousness", cfg["latent_infectiousness"], errors, nonnegative=True)
    if is_real_number(cfg["latent_infectiousness"]) and cfg["latent_infectiousness"] > 1:
        errors.append("Out-of-range parameter: latent_infectiousness must be <= 1")
    initial_ok = True
    initial = {}
    for name in ("S0", "E0", "I0", "R0"):
        if not check_number(f"Initial {name}", cfg[name], errors, nonnegative=True):
            initial_ok = False
        initial[name] = cfg[name]
    if n_ok and initial_ok:
        check_initial_conditions(initial, cfg["N"], errors)
    check_time_parameters(cfg["days"], cfg["dt"], errors)
    return errors


class SEIRModel:
    """SEIR model with bilinear transmission scaled by the contact rate r.

    force = beta * r * (I + latent_infectiousness * E) * S / N
    dS/dt = -force
    dE/dt =  force - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
    """

    def __init__(self, config=None):
        cfg = _resolve_config(config)
        raise_if_errors(validate_seir_config(cfg), "SEIR")
        self.config = cfg
        self.N = float(cfg["N"])
        self.S0 = float(cfg["S0"])
        self.E0 = float(cfg["E0"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.latent_infectiousness = float(cfg["latent_infectiousness"])

    def basic_reproduction_number(self) -> float:
        """R0 = beta * r / gamma; infinity if gamma = 0 (no division by zero)."""
        if self.gamma == 0:
            return float("inf") if self.beta * self.r > 0 else 0.0
        return self.beta * self.r / self.gamma

    def run_simulation(self) -> dict:
        """Integrate the model; returns daily S, E, I, R, time and R0_basic."""
        cfg = {
            "N": self.N, "S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0,
            "beta": self.beta, "sigma": self.sigma, "gamma": self.gamma, "r": self.r,
            "days": self.days, "dt": self.dt,
            "latent_infectiousness": self.latent_infectiousness,
        }
        raise_if_errors(validate_seir_config(cfg), "SEIR")
        beta_r = self.beta * self.r
        sigma, gamma, n_pop = self.sigma, self.gamma, self.N
        eps = self.latent_infectiousness

        def deriv(y):
            s, e, i, _ = y
            force = beta_r * (i + eps * e) * s / n_pop
            return np.array([-force, force - sigma * e, sigma * e - gamma * i, gamma * i])

        out = euler_daily(deriv, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt)
        return {
            "S": out[:, 0].copy(),
            "E": out[:, 1].copy(),
            "I": out[:, 2].copy(),
            "R": out[:, 3].copy(),
            "time": np.arange(self.days + 1),
            "R0_basic": self.basic_reproduction_number(),
        }
