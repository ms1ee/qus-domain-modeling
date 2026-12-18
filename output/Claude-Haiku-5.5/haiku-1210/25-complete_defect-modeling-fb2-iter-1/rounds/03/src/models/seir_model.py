"""SEIR (Susceptible-Exposed-Infectious-Recovered) model (PRD 2.1 and 2.5)."""

from __future__ import annotations

import logging

import numpy as np

from models.base import Model, check_non_negative, check_positive

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000.0,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "E0": 0.0,
    "I0": 1.0,
    "R0": 0.0,  # initial recovered count
    "days": 160,
    "dt": 1.0,
    # Relative infectiousness of exposed individuals (0 = not infectious during incubation).
    "latent_infectivity": 0.0,
}


class SEIRModel(Model):
    """SEIR model with optional infectiousness during the incubation period.

    Equations (N total population, eps = latent_infectivity):
        dS/dt = -beta*S*(I + eps*E)/N
        dE/dt =  beta*S*(I + eps*E)/N - sigma*E
        dI/dt =  sigma*E - gamma*I
        dR/dt =  gamma*I

    The model is advanced with the explicit Euler method using the configured
    time step, sampling the state once per day. The default S0 is
    N - E0 - I0 - R0 (N-1 with the PRD defaults). If the supplied initial
    compartments do not sum to N, S0 is recomputed as N - E0 - I0 - R0 and a
    warning is logged. The basic reproduction number is available as
    ``basic_reproduction_number`` (also returned as "R0_basic" by run_simulation).
    """

    def __init__(self, config=None) -> None:
        user_config = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_config)
        if "S0" not in user_config:
            cfg["S0"] = float(cfg["N"]) - float(cfg["E0"]) - float(cfg["I0"]) - float(cfg["R0"])
        super().__init__("SEIR", cfg["days"], cfg["dt"])
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.initial_recovered = check_non_negative("R0", cfg["R0"])
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.latent_infectivity = check_non_negative(
            "latent_infectivity", cfg["latent_infectivity"]
        )
        total = self.S0 + self.E0 + self.I0 + self.initial_recovered
        if abs(total - self.N) > 1e-6 * self.N:
            logger.warning(
                "Initial compartments sum to %s instead of N=%s; recomputing S0", total, self.N
            )
            self.S0 = max(self.N - self.E0 - self.I0 - self.initial_recovered, 0.0)
        self.R0_basic = self.beta / self.gamma
        self.basic_reproduction_number = self.R0_basic

    def _rhs(self, state: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = state
        infection = self.beta * s * (i + self.latent_infectivity * e) / self.N
        return np.array(
            [
                -infection,
                infection - self.sigma * e,
                self.sigma * e - self.gamma * i,
                self.gamma * i,
            ]
        )

    def _euler_integrate(self) -> np.ndarray:
        """Explicit Euler integration sampled once per day."""
        state = np.array(
            [self.S0, self.E0, self.I0, self.initial_recovered], dtype=float
        )
        history = np.empty((self.simulation_days + 1, 4), dtype=float)
        history[0] = state
        for day in range(1, self.simulation_days + 1):
            for _ in range(self.steps_per_day):
                state = state + self.step_size * self._rhs(state)
                state = np.maximum(state, 0.0)
            if not np.all(np.isfinite(state)):
                raise ValueError(f"SEIR simulation diverged on day {day}")
            history[day] = state
        return history

    def run_simulation(self) -> dict:
        """Simulate the model.

        Returns:
            dict with keys "S", "E", "I", "R", "time" (arrays, one value per day)
            and "R0_basic" (float, beta / gamma).
        """
        logger.info("Running SEIR model for %d days", self.simulation_days)
        history = self._euler_integrate()
        return {
            "S": history[:, 0].copy(),
            "E": history[:, 1].copy(),
            "I": history[:, 2].copy(),
            "R": history[:, 3].copy(),
            "time": self.time_axis(),
            "R0_basic": float(self.R0_basic),
        }
