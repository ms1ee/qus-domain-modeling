"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Discrete daily update (explicit Euler with step dt, one record per day):
    infection = beta * S * (I + f * E) / N
    S <- S - infection * h
    E <- E + (infection - sigma * E) * h
    I <- I + (sigma * E - gamma * I) * h
    R <- R + gamma * I * h
where h = dt is the step length in days and ``f`` (``latent_infectivity``) is the
relative infectiousness of exposed individuals during the incubation period.
The basic reproduction number is R0 = beta * (1/gamma + f/sigma); for f = 0 this
reduces to beta/gamma as stated in the PRD.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.base_model import EpidemicModel


class SEIRModel(EpidemicModel):
    """SEIR epidemic model with optional infectiousness during incubation."""

    DEFAULTS: Dict[str, Any] = {
        "N": 10000,
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "S0": None,
        "E0": 0,
        "I0": 1,
        "R0": 0,
        "days": 160,
        "dt": 1.0,
        "latent_infectivity": 0.0,
    }

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(self.DEFAULTS)
        cfg.update(config or {})
        super().__init__("SEIR", cfg["N"], cfg["days"], cfg["dt"])
        self.N = self.population_size
        self.transmission_rate = self.check_rate("beta", cfg["beta"])
        self.incubation_rate = self.check_rate("sigma", cfg["sigma"])
        self.recovery_rate = self.check_rate("gamma", cfg["gamma"])
        self.latent_infectivity = self.check_rate(
            "latent_infectivity", cfg["latent_infectivity"], allow_zero=True
        )
        self.initial_exposed = self.to_float("E0", cfg["E0"])
        self.initial_infectious = self.to_float("I0", cfg["I0"])
        self.initial_recovered = self.to_float("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.initial_susceptible = (
                self.N - self.initial_exposed - self.initial_infectious - self.initial_recovered
            )
        else:
            self.initial_susceptible = self.to_float("S0", cfg["S0"])
        self.check_initial_conditions(
            {
                "S0": self.initial_susceptible,
                "E0": self.initial_exposed,
                "I0": self.initial_infectious,
                "R0": self.initial_recovered,
            },
            self.N,
        )

    @property
    def infectious_during_incubation(self) -> bool:
        """True when exposed individuals can transmit the infection."""
        return self.latent_infectivity > 0.0

    def basic_reproduction_number(self) -> float:
        """Basic reproduction number beta * (1/gamma + f/sigma)."""
        beta, gamma, sigma, f = (
            self.transmission_rate,
            self.recovery_rate,
            self.incubation_rate,
            self.latent_infectivity,
        )
        return beta * (1.0 / gamma + f / sigma)

    def _rates(self, y: np.ndarray) -> np.ndarray:
        """Time derivative of the SEIR state (normalised contact form)."""
        s, e, i, _ = y
        infection = self.transmission_rate * s * (i + self.latent_infectivity * e) / self.N
        progression = self.incubation_rate * e
        recovery = self.recovery_rate * i
        return np.array([-infection, infection - progression, progression - recovery, recovery])

    def run_simulation(self) -> Dict[str, Any]:
        """Simulate the model with an explicit daily-step update.

        Returns:
            Dictionary with arrays ``"S"``, ``"E"``, ``"I"``, ``"R"`` and ``"time"``
            (one value per day from day 0 to day ``simulation_days``), and
            ``"R0_basic"`` (float).
        """
        steps_per_day = max(1, int(round(1.0 / self.time_step)))
        h = self.time_step if steps_per_day == 1 else 1.0 / steps_per_day
        days = self.simulation_days

        y = np.array(
            [
                self.initial_susceptible,
                self.initial_exposed,
                self.initial_infectious,
                self.initial_recovered,
            ],
            dtype=float,
        )
        trajectory = np.empty((days + 1, 4), dtype=float)
        trajectory[0] = y
        for day in range(1, days + 1):
            for _ in range(steps_per_day):
                y = np.maximum(y + h * self._rates(y), 0.0)
            if not np.all(np.isfinite(y)):
                raise ValueError(f"SEIR integration diverged on day {day}")
            trajectory[day] = y

        return {
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "time": np.arange(days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number()),
        }
