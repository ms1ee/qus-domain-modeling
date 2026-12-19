"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (normalised contact form, consistent with the PRD's R0 = beta/gamma convention):
    dS/dt = -beta * S * (I + f * E) / N
    dE/dt = beta * S * (I + f * E) / N - sigma * E
    dI/dt = sigma * E - gamma * I
    dR/dt = gamma * I
where ``f`` (``latent_infectivity``) is the relative infectiousness of exposed
individuals during the incubation period (f = 0 means no latent infectiousness).
The basic reproduction number is R0 = beta * (1/gamma + f/sigma); for f = 0 this
reduces to beta/gamma.

The ODE system is integrated with scipy's adaptive Runge-Kutta (DOP853) solver at
tight tolerances, so the daily output approximates the exact solution closely.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np
from scipy.integrate import solve_ivp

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

    def _derivatives(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR system (normalised contact form)."""
        s, e, i, _ = y
        infection = self.transmission_rate * s * (i + self.latent_infectivity * e) / self.N
        progression = self.incubation_rate * e
        recovery = self.recovery_rate * i
        return np.array([-infection, infection - progression, progression - recovery, recovery])

    def run_simulation(self) -> Dict[str, Any]:
        """Simulate the model.

        Returns:
            Dictionary with arrays ``"S"``, ``"E"``, ``"I"``, ``"R"`` and ``"time"``
            (one value per day from day 0 to day ``simulation_days``), and
            ``"R0_basic"`` (float).

        Raises:
            ValueError: If the numerical solver fails.
        """
        y0 = np.array(
            [
                self.initial_susceptible,
                self.initial_exposed,
                self.initial_infectious,
                self.initial_recovered,
            ]
        )
        t_eval = np.arange(self.simulation_days + 1, dtype=float)
        solution = solve_ivp(
            self._derivatives,
            (0.0, float(self.simulation_days)),
            y0,
            method="DOP853",
            t_eval=t_eval,
            rtol=1e-10,
            atol=1e-10,
        )
        if not solution.success or solution.y.shape[1] != t_eval.size:
            raise ValueError(f"SEIR integration failed: {solution.message}")
        trajectory = np.maximum(solution.y.T, 0.0)
        return {
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "time": t_eval.copy(),
            "R0_basic": float(self.basic_reproduction_number()),
        }
