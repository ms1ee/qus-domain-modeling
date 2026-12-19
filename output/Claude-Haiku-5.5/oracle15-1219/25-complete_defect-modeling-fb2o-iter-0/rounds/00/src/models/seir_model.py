"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import numpy as np

from .base_model import (
    EpidemicModel,
    check_population_split,
    merge_config,
    rk4_integrate,
    validate_non_negative,
    validate_positive,
)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "S0": None,  # None -> N - E0 - I0 - R0
    "E0": 0.0,
    "I0": 1.0,
    "R0": 0.0,  # initial recovered count
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "days": 160,
    "dt": 1.0,
    "infectious_during_latent": False,
    "latent_infectiousness": 0.5,  # relative infectiousness of exposed people, if enabled
}


class SEIRModel(EpidemicModel):
    """SEIR model with an optional infectious latent (exposed) period.

    Force of infection: beta * S * (I + f * E) / N where f = latent_infectiousness
    when ``infectious_during_latent`` is True and f = 0 otherwise.
    """

    def __init__(self, config: Optional[Mapping[str, Any]] = None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        if cfg["S0"] is None:
            cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
        super().__init__("SEIR", cfg["N"], cfg["days"], cfg["dt"])
        self.beta = validate_non_negative(cfg["beta"], "beta")
        self.sigma = validate_positive(cfg["sigma"], "sigma")
        self.gamma = validate_positive(cfg["gamma"], "gamma")
        self.initial_susceptible = validate_non_negative(cfg["S0"], "S0")
        self.initial_exposed = validate_non_negative(cfg["E0"], "E0")
        self.initial_infectious = validate_non_negative(cfg["I0"], "I0")
        self.initial_recovered = validate_non_negative(cfg["R0"], "R0")
        flag = cfg["infectious_during_latent"]
        if not isinstance(flag, bool):
            raise ValueError(f"infectious_during_latent must be a boolean, got {flag!r}")
        self.infectious_during_latent = flag
        self.latent_infectiousness = validate_non_negative(
            cfg["latent_infectiousness"], "latent_infectiousness"
        )
        check_population_split(
            self.N,
            {
                "S0": self.initial_susceptible,
                "E0": self.initial_exposed,
                "I0": self.initial_infectious,
                "R0": self.initial_recovered,
            },
        )
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        s, e, i, _ = y
        pool = i
        if self.infectious_during_latent:
            pool = i + self.latent_infectiousness * e
        new_infections = self.beta * s * pool / self.N
        progressions = self.sigma * e
        recoveries = self.gamma * i
        return np.array([-new_infections, new_infections - progressions,
                         progressions - recoveries, recoveries])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns:
            dict with keys "S", "E", "I", "R", "time" (arrays, one value per day) and
            "R0_basic" (float, beta / gamma).
        """
        out = rk4_integrate(
            self._derivative,
            [self.initial_susceptible, self.initial_exposed,
             self.initial_infectious, self.initial_recovered],
            self.days,
            self.dt,
        )
        return {
            "S": out[:, 0].copy(),
            "E": out[:, 1].copy(),
            "I": out[:, 2].copy(),
            "R": out[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
