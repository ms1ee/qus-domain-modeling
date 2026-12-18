"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (frequency-dependent form):
    force = beta * (I + k * E) * S / N      (k = latent_infectivity)
    dS/dt = -force
    dE/dt = force - sigma * E
    dI/dt = sigma * E - gamma * I
    dR/dt = gamma * I
k = 0 means exposed individuals are not infectious (standard SEIR); k > 0
models infectiousness during the incubation (latent) period.
The basic reproduction number reported is R0 = beta / gamma.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.base import (
    as_nonnegative,
    as_positive,
    as_positive_int,
    check_initial_sum,
    check_time_step,
    merge_config,
    resolve_susceptible,
    rk4_integrate,
)

# PRD defaults: beta=0.03, sigma=0.1, gamma=0.1, 160 days, N=10000, S0=N-1, E0=0, I0=1, R0=0
DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,  # None -> N - E0 - I0 - R0
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_infectivity": 0.0,
}


class SEIRModel:
    """SEIR model simulated over a number of days."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Create the model.

        Args:
            config: None for the PRD parameters, or a dict overriding any of
                N, beta, sigma, gamma, S0, E0, I0, R0, days, dt and
                latent_infectivity.

        Raises:
            ValueError: if any parameter is invalid or the initial compartments
                do not add up to N.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.name = "SEIR"
        self.N = as_positive_int("N", cfg["N"])
        self.beta = as_nonnegative("beta", cfg["beta"])
        self.sigma = as_nonnegative("sigma", cfg["sigma"])
        self.gamma = as_positive("gamma", cfg["gamma"])
        self.latent_infectivity = as_nonnegative("latent_infectivity", cfg["latent_infectivity"])
        self.E0 = as_nonnegative("E0", cfg["E0"])
        self.I0 = as_nonnegative("I0", cfg["I0"])
        self.R_init = as_nonnegative("R0", cfg["R0"])
        self.S0 = resolve_susceptible(cfg, self.N, ["E0", "I0", "R0"])
        self.days = as_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        check_initial_sum(
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R_init}, self.N
        )

    def _derivatives(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        s_val, e_val, i_val = y[0], y[1], y[2]
        force = self.beta * (i_val + self.latent_infectivity * e_val) * s_val / self.N
        progression = self.sigma * e_val
        recoveries = self.gamma * i_val
        return np.array([-force, force - progression, progression - recoveries, recoveries])

    def run_simulation(self) -> Dict[str, Any]:
        """Run the simulation.

        Returns:
            dict with keys "S", "E", "I", "R", "time" (arrays of length days + 1)
            and "R0_basic" (float, beta / gamma).
        """
        trajectory = rk4_integrate(
            self._derivatives,
            [self.S0, self.E0, self.I0, self.R_init],
            self.days,
            self.dt,
        )
        return {
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.beta / self.gamma),
        }
