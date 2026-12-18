"""SEIR (Susceptible-Exposed-Infectious-Recovered) model (PRD Section 2.1).

The model is advanced with a daily difference scheme (one step per day), which
matches the PRD's day-based SEIR simulation (no ``dt`` parameter):

    force_t   = beta * S_t * I_eff_t / N, where I_eff = I (default) or I + E
                when the latent period is infectious
    new_inf   = force_t                     (S -> E)
    progress  = sigma * E_t                 (E -> I)
    recover   = gamma * I_t                 (I -> R)
    S_{t+1} = S_t - new_inf
    E_{t+1} = E_t + new_inf - progress
    I_{t+1} = I_t + progress - recover
    R_{t+1} = R_t + recover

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
        self.days, _ = check_time_settings(cfg["days"], 1.0)
        self.dt = 1.0  # the SEIR scheme advances one day per step
        self.latent_period_infectious = bool(cfg["latent_period_infectious"])
        check_population_split(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0},
        )
        self.basic_reproduction_number = self.beta / self.gamma
        self.result: Optional[Dict[str, np.ndarray]] = None

    def run_simulation(self) -> Dict[str, object]:
        """Run the daily-step simulation.

        Returns:
            dict with arrays "S", "E", "I", "R", "time" (one value per day, day
            0..days) and "R0_basic" (float, beta / gamma).
        """
        n = self.days + 1
        s_arr = np.zeros(n)
        e_arr = np.zeros(n)
        i_arr = np.zeros(n)
        r_arr = np.zeros(n)
        s_arr[0], e_arr[0], i_arr[0], r_arr[0] = self.S0, self.E0, self.I0, self.R0

        for t in range(self.days):
            s, e, i, r = s_arr[t], e_arr[t], i_arr[t], r_arr[t]
            effective_infectious = i + e if self.latent_period_infectious else i
            new_infections = min(self.beta * s * effective_infectious / self.N, s)
            progression = min(self.sigma * e, e + new_infections)
            recovery = min(self.gamma * i, i + progression)
            s_arr[t + 1] = s - new_infections
            e_arr[t + 1] = e + new_infections - progression
            i_arr[t + 1] = i + progression - recovery
            r_arr[t + 1] = r + recovery

        self.result = {
            "S": s_arr,
            "E": e_arr,
            "I": i_arr,
            "R": r_arr,
            "time": np.arange(n, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
        return self.result
