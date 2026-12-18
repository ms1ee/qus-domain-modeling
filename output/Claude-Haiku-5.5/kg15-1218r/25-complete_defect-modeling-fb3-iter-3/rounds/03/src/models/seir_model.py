"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model.

Equations:
    dS/dt = -beta * S * T / N
    dE/dt =  beta * S * T / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
where T = I (default) or T = I + E when exposed individuals are infectious
during the latent period (``infectious_during_latent=True``).

The system is advanced with the explicit Euler scheme using a time step
``dt`` (in days); each day is split into round(1/dt) equal steps.
"""

from __future__ import annotations

import math

import numpy as np

from models.base import (
    EpidemicModel,
    check_closed_population,
    check_non_negative,
    merge_config,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,          # None -> N - E0 - I0 - R0 (PRD: S0 = N - 1)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "infectious_during_latent": False,
}


class SEIRModel(EpidemicModel):
    """SEIR model with an optional infectious latent period.

    Attributes:
        N: total population.
        beta, sigma, gamma: transmission, incubation-to-infection and
            recovery rates.
        infectious_during_latent: whether exposed individuals transmit.
        basic_reproduction_number: beta / gamma (inf when gamma is 0).
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        super().__init__("SEIR", cfg["N"], cfg["days"], cfg["dt"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = float(self.N) - self.E0 - self.I0 - self.R0
        else:
            self.S0 = check_non_negative("S0", cfg["S0"])
        self.infectious_during_latent = bool(cfg["infectious_during_latent"])
        check_closed_population(
            self.S0 + self.E0 + self.I0 + self.R0, self.N, "SEIR model"
        )
        if self.gamma > 0:
            self.basic_reproduction_number = self.beta / self.gamma
        else:
            self.basic_reproduction_number = math.inf

    # Aliases matching the names used in the domain model.
    @property
    def transmissionRate(self) -> float:
        """Alias of ``beta``."""
        return self.beta

    @property
    def incubationRate(self) -> float:
        """Alias of ``sigma``."""
        return self.sigma

    @property
    def recoveryRate(self) -> float:
        """Alias of ``gamma``."""
        return self.gamma

    @property
    def infectiousDuringLatentPeriod(self) -> bool:
        """Alias of ``infectious_during_latent``."""
        return self.infectious_during_latent

    def derivatives(self, t, y=None) -> np.ndarray:
        """Right-hand side of the SEIR equations for state [S, E, I, R].

        Accepts either ``derivatives(y)`` or the ODE-solver style
        ``derivatives(t, y)``; the time argument is unused because the
        system is autonomous.
        """
        state = t if y is None else y
        state = np.asarray(state, dtype=float).reshape(-1)
        if state.size != 4:
            raise ValueError("SEIR state vector must contain [S, E, I, R]")
        susceptible, exposed, infected, _recovered = state
        transmitters = infected + exposed if self.infectious_during_latent else infected
        new_infections = self.beta * susceptible * transmitters / self.N
        progression = self.sigma * exposed
        recoveries = self.gamma * infected
        return np.array([
            -new_infections,
            new_infections - progression,
            progression - recoveries,
            recoveries,
        ])

    def run_simulation(self) -> dict:
        """Run the simulation with explicit Euler steps of size dt.

        Returns:
            dict with keys "S", "E", "I", "R", "time" (arrays, one value per
            day from day 0 to day ``days``) and "R0_basic" (beta / gamma).
        """
        h = 1.0 / self.steps_per_day
        state = np.array([self.S0, self.E0, self.I0, self.R0], dtype=float)
        trajectory = np.empty((self.days + 1, 4), dtype=float)
        trajectory[0] = state
        for day in range(1, self.days + 1):
            for _ in range(self.steps_per_day):
                state = state + h * self.derivatives(state)
            if not np.all(np.isfinite(state)):
                raise RuntimeError(f"numerical integration diverged on day {day}")
            trajectory[day] = state
        return {
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
