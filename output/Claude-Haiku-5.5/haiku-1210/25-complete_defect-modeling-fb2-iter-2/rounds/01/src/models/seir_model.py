"""SEIR (Susceptible-Exposed-Infectious-Recovered) model (PRD Section 2.1).

Dynamics:
    force = beta * S * I_eff / N, where I_eff = I (default) or I + E when the
            latent period is infectious (``latent_period_infectious=True``)
    dS/dt = -force
    dE/dt =  force - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

Configuration keys accept the snake_case names used throughout the project as
well as the PRD/domain-model camelCase names as aliases.
"""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from models._common import (
    check_int,
    check_number,
    check_population_split,
    check_time_settings,
    integrate_ode,
    merge_config,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_period_infectious": False,
}

# Alternative names accepted for each canonical configuration key.
CONFIG_ALIASES = {
    "beta": ("transmission_rate", "transmissionRate"),
    "sigma": ("incubation_to_infection_rate", "incubationToInfectionRate", "incubation_rate"),
    "gamma": ("recovery_rate", "recoveryRate"),
    "days": ("simulation_days", "simulationDays"),
    "latent_period_infectious": (
        "latentPeriodInfectious",
        "latent_infectious",
        "latent_period_infectiousness",
    ),
    "S0": ("initial_susceptible", "initialSusceptible"),
    "E0": ("initial_exposed", "initialExposed"),
    "I0": ("initial_infectious", "initialInfectious"),
    "R0": ("initial_recovered", "initialRecovered"),
    "N": ("total_population", "totalPopulation", "population"),
}


def _apply_aliases(config: Optional[dict]) -> Optional[dict]:
    """Copy alias keys onto their canonical names when the canonical key is absent."""
    if config is None:
        return None
    resolved = dict(config)
    for canonical, aliases in CONFIG_ALIASES.items():
        if canonical in resolved:
            continue
        for alias in aliases:
            if alias in resolved:
                resolved[canonical] = resolved[alias]
                break
    return resolved


class SEIRModel:
    """SEIR model with an optional infectious latent period.

    When ``S0`` is absent from the config it is derived as N - E0 - I0 - R0,
    which gives S0 = N - 1 for the PRD defaults.
    """

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, _apply_aliases(config))
        self.N = check_int("N", cfg["N"], 1)
        self.beta = check_number("beta", cfg["beta"], non_negative=True)
        self.sigma = check_number("sigma", cfg["sigma"], positive=True)
        self.gamma = check_number("gamma", cfg["gamma"], positive=True)
        self.E0 = check_int("E0", cfg["E0"], 0)
        self.I0 = check_int("I0", cfg["I0"], 0)
        self.R0 = check_int("R0", cfg["R0"], 0)
        if cfg.get("S0") is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = check_int("S0", cfg["S0"], 0)
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        self.latent_period_infectious = bool(cfg["latent_period_infectious"])
        check_population_split(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0},
        )
        self.basic_reproduction_number = self.beta / self.gamma
        self.result: Optional[Dict[str, np.ndarray]] = None

    def _rhs(self, t: float, y) -> list:
        """Right-hand side of the SEIR equations."""
        susceptible, exposed, infectious, _ = y
        effective_infectious = (
            infectious + exposed if self.latent_period_infectious else infectious
        )
        force = self.beta * susceptible * effective_infectious / self.N
        return [
            -force,
            force - self.sigma * exposed,
            self.sigma * exposed - self.gamma * infectious,
            self.gamma * infectious,
        ]

    def run_simulation(self) -> Dict[str, object]:
        """Run the simulation.

        Returns:
            dict with arrays "S", "E", "I", "R", "time" (one value per day) and
            "R0_basic" (float, beta / gamma).
        """
        initial = [self.S0, self.E0, self.I0, self.R0]
        state = integrate_ode(self._rhs, initial, self.days, self.dt)
        self.result = {
            "S": state[:, 0].copy(),
            "E": state[:, 1].copy(),
            "I": state[:, 2].copy(),
            "R": state[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
        return self.result
