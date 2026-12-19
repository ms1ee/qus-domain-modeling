"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

from __future__ import annotations

import numpy as np

from .numerics import (check_days, check_number, check_total, merge_config,
                       rk4_integrate)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,          # None -> N - E0 - I0 - R0
    "E0": 0,
    "I0": 1,
    "R0": 0,             # initial recovered count
    "days": 180,
    "dt": 1.0,
    "latent_infectiousness": 0.0,  # relative infectiousness of E individuals
}


class SEIRModel:
    """SEIR model with mass-action contacts.

    Force of infection: lam = beta*r*(I + c*E)/N, where r is the contact
    rate and c the relative infectiousness during the latent period.

    dS/dt = -lam*S
    dE/dt = lam*S - sigma*E
    dI/dt = sigma*E - gamma*I
    dR/dt = gamma*I
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_number("N", cfg["N"], 0.0, strict=True)
        self.beta = check_number("beta", cfg["beta"], 0.0)
        self.sigma = check_number("sigma (incubation-to-infection rate)",
                                  cfg["sigma"], 0.0, strict=True)
        self.gamma = check_number("gamma (recovery rate)", cfg["gamma"], 0.0,
                                  strict=True)
        self.r = check_number("r (contact rate)", cfg["r"], 0.0)
        self.latent_infectiousness = check_number(
            "latent_infectiousness", cfg["latent_infectiousness"], 0.0)
        self.E0 = check_number("E0", cfg["E0"], 0.0)
        self.I0 = check_number("I0", cfg["I0"], 0.0)
        self.initial_recovered = check_number("R0 (initial recovered)",
                                              cfg["R0"], 0.0)
        s0 = cfg["S0"]
        if s0 is None:
            s0 = self.N - self.E0 - self.I0 - self.initial_recovered
        self.S0 = check_number("S0", s0, 0.0)
        self.days = check_days(cfg["days"])
        self.dt = check_number("dt", cfg["dt"], 0.0, strict=True)
        check_total(self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0,
                             "R0": self.initial_recovered})

    @property
    def basic_reproduction_number(self) -> float:
        """Basic reproduction number beta*r*(1/gamma + c/sigma)."""
        return self.beta * self.r * (
            1.0 / self.gamma + self.latent_infectiousness / self.sigma)

    def _derivatives(self, state: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = state
        force = self.beta * self.r * (i + self.latent_infectiousness * e) \
            / self.N
        infection = force * s
        progression = self.sigma * e
        recovery = self.gamma * i
        return np.array([-infection, infection - progression,
                         progression - recovery, recovery])

    def run_simulation(self) -> dict:
        """Simulate the model.

        Returns:
            dict with arrays "S", "E", "I", "R", "time" (day 0..days) and the
            float "R0_basic".
        """
        states = rk4_integrate(
            self._derivatives,
            [self.S0, self.E0, self.I0, self.initial_recovered],
            self.days, self.dt)
        return {
            "S": states[:, 0],
            "E": states[:, 1],
            "I": states[:, 2],
            "R": states[:, 3],
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
