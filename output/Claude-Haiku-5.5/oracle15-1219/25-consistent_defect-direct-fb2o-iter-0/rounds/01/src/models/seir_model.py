"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model."""

import math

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
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    # When True, exposed individuals also transmit during the incubation period.
    "exposed_infectious": False,
}


class SEIRModel:
    """SEIR model with contact-rate-scaled transmission.

        dS/dt = -beta*r*S*I_eff/N
        dE/dt =  beta*r*S*I_eff/N - sigma*E
        dI/dt =  sigma*E - gamma*I
        dR/dt =  gamma*I

    where I_eff = I (or I + E when exposed_infectious is True).

    Args:
        config: None for the PRD parameters (N=10000, S0=N-1, E0=0, I0=1, R0=0),
            or a dict overriding DEFAULT_CONFIG.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
            if "S0" not in config and all(
                is_real_number(cfg[k]) for k in ("N", "E0", "I0", "R0")
            ):
                cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
        errors = []
        N = collect_population(cfg["N"], errors)
        beta = collect_rate("transmission rate beta", cfg["beta"], errors)
        sigma = collect_rate("incubation-to-infection rate sigma", cfg["sigma"], errors)
        gamma = collect_rate("recovery rate gamma", cfg["gamma"], errors)
        r = collect_rate("contact rate r", cfg["r"], errors)
        init = collect_initial_conditions(
            N,
            {"S0": cfg["S0"], "E0": cfg["E0"], "I0": cfg["I0"], "R0": cfg["R0"]},
            errors,
        )
        days, dt = collect_time(cfg["days"], cfg["dt"], errors)
        if not isinstance(cfg["exposed_infectious"], bool):
            errors.append("exposed_infectious must be a boolean")
        raise_on_errors("SEIR", errors)

        self.N = N
        self.beta = beta
        self.sigma = sigma
        self.gamma = gamma
        self.r = r
        self.S0 = init["S0"]
        self.E0 = init["E0"]
        self.I0 = init["I0"]
        self.R0 = init["R0"]
        self.days = days
        self.dt = dt
        self.exposed_infectious = cfg["exposed_infectious"]
        self.R0_basic = self._basic_reproduction_number()

    def _basic_reproduction_number(self):
        """Basic reproduction number, guarding against division by zero."""
        if self.gamma == 0:
            return math.inf
        duration = 1.0 / self.gamma
        if self.exposed_infectious:
            if self.sigma == 0:
                return math.inf
            duration += 1.0 / self.sigma
        return self.beta * self.r * duration

    def _derivatives(self, y):
        """Right-hand side of the SEIR equations."""
        S, E, I, R = y
        infectious = I + E if self.exposed_infectious else I
        new_infections = self.beta * self.r * S * infectious / self.N
        return np.array([
            -new_infections,
            new_infections - self.sigma * E,
            self.sigma * E - self.gamma * I,
            self.gamma * I,
        ])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with "S", "E", "I", "R", "time" numpy arrays (one value per day)
            and "R0_basic" (float basic reproduction number).
        """
        traj = integrate_daily(
            self._derivatives, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.R0_basic),
        }
