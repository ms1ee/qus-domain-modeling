"""Susceptible-Infectious-Recovered (SIR) model.

Equations (normalised contact form):
    dS/dt = -beta * S * I / N
    dI/dt = beta * S * I / N - gamma * I
    dR/dt = gamma * I
The basic reproduction number is R0 = beta / gamma, as specified by the PRD.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.base_model import EpidemicModel


class SIRModel(EpidemicModel):
    """SIR epidemic model."""

    DEFAULTS: Dict[str, Any] = {
        "N": 10000,
        "beta": 0.05,
        "gamma": 0.1,
        "S0": None,
        "I0": 1,
        "R0": 0,
        "days": 100,
        "dt": 1.0,
    }

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(self.DEFAULTS)
        cfg.update(config or {})
        super().__init__("SIR", cfg["N"], cfg["days"], cfg["dt"])
        self.beta = self.check_rate("beta", cfg["beta"])
        self.gamma = self.check_rate("gamma", cfg["gamma"])
        self.initial_infectious = self.to_float("I0", cfg["I0"])
        # R0 in the configuration denotes the initial number of recovered people.
        self.initial_recovered = self.to_float("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.initial_susceptible = (
                self.population_size - self.initial_infectious - self.initial_recovered
            )
        else:
            self.initial_susceptible = self.to_float("S0", cfg["S0"])
        self.check_initial_conditions(
            {
                "S0": self.initial_susceptible,
                "I0": self.initial_infectious,
                "R0": self.initial_recovered,
            },
            self.population_size,
        )

    @property
    def basic_reproduction_number(self) -> float:
        """Basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR system."""
        s, i, _ = y
        infection = self.beta * s * i / self.population_size
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Simulate the model.

        Returns:
            Dictionary with keys ``"S"``, ``"I"`` and ``"R"`` (one value per day).
        """
        y0 = np.array([self.initial_susceptible, self.initial_infectious, self.initial_recovered])
        trajectory = self.rk4_integrate(self._derivatives, y0)
        return {
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
