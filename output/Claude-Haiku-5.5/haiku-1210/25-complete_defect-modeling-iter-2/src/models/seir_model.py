"""Susceptible-Exposed-Infectious-Recovered (SEIR) compartmental model."""

from __future__ import annotations

import numpy as np

from config import SEIR_DEFAULTS, merge_config
from models.integrator import integrate_rk4
from validation import (check_days, check_non_negative, check_positive,
                        check_time_step, resolve_susceptible)


class SEIRModel:
    """SEIR model with optional infectiousness during the latent (exposed) period.

    dS/dt = -beta*(I + eps*E)*S/N
    dE/dt = beta*(I + eps*E)*S/N - sigma*E
    dI/dt = sigma*E - gamma*I
    dR/dt = gamma*I

    ``eps`` is the configuration key ``latent_infectiousness`` (0 = exposed individuals
    do not transmit). The basic reproduction number is
    ``beta*(1/gamma + eps/sigma)``, which equals ``beta/gamma`` when ``eps = 0``.
    """

    def __init__(self, config=None):
        cfg = merge_config(SEIR_DEFAULTS, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.latent_infectiousness = check_non_negative(
            "latent_infectiousness", cfg["latent_infectiousness"])
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.initial_recovered = check_non_negative("R0", cfg["R0"])
        self.S0 = resolve_susceptible(
            self.N, cfg["S0"],
            {"E0": self.E0, "I0": self.I0, "R0": self.initial_recovered})
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])

    def basic_reproduction_number(self) -> float:
        """Basic reproduction number including transmission from the latent period."""
        return self.beta * (1.0 / self.gamma + self.latent_infectiousness / self.sigma)

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        new_infections = self.beta * (i + self.latent_infectiousness * e) * s / self.N
        return np.array([-new_infections,
                         new_infections - self.sigma * e,
                         self.sigma * e - self.gamma * i,
                         self.gamma * i])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns
        -------
        dict
            ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"time"`` numpy arrays (day 0 to ``days``)
            and ``"R0_basic"`` (float).
        """
        y0 = [self.S0, self.E0, self.I0, self.initial_recovered]
        traj = integrate_rk4(self._derivatives, y0, self.days, self.dt)
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number()),
        }
