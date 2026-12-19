"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

The model is run as a discrete-time Markov chain with expected transition counts.
Within each time step of length dt the probability that a susceptible becomes exposed
is 1 - exp(-beta * I_eff / N * dt), an exposed person becomes infectious with
probability 1 - exp(-sigma * dt) and an infectious person recovers with probability
1 - exp(-gamma * dt).
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import numpy as np

from .base_model import (
    EpidemicModel,
    check_population_split,
    merge_config,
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

    Force of infection: beta * (I + f * E) / N where f = latent_infectiousness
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

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns:
            dict with keys "S", "E", "I", "R", "time" (arrays, one value per day) and
            "R0_basic" (float, beta / gamma).
        """
        steps_per_day = max(1, int(round(1.0 / self.dt)))
        h = 1.0 / steps_per_day
        s = float(self.initial_susceptible)
        e = float(self.initial_exposed)
        i = float(self.initial_infectious)
        r = float(self.initial_recovered)
        history = np.empty((self.days + 1, 4), dtype=float)
        history[0] = (s, e, i, r)
        p_ei = -np.expm1(-self.sigma * h)
        p_ir = -np.expm1(-self.gamma * h)
        latent_weight = self.latent_infectiousness if self.infectious_during_latent else 0.0
        for day in range(1, self.days + 1):
            for _ in range(steps_per_day):
                pool = i + latent_weight * e
                force = self.beta * pool / self.N
                p_se = -np.expm1(-force * h)
                new_exposed = s * p_se
                new_infectious = e * p_ei
                new_recovered = i * p_ir
                s -= new_exposed
                e += new_exposed - new_infectious
                i += new_infectious - new_recovered
                r += new_recovered
            history[day] = (s, e, i, r)
        return {
            "S": history[:, 0].copy(),
            "E": history[:, 1].copy(),
            "I": history[:, 2].copy(),
            "R": history[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
