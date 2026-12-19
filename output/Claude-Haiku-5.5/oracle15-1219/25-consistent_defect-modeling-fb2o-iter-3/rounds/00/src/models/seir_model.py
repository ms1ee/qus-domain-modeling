"""Standard SEIR (Susceptible-Exposed-Infectious-Recovered) model."""

import numpy as np

from config import SEIR_DEFAULTS
from models.base import EpidemicModel
from parameter_validator import validate_or_raise
from utils import check_population_conservation, default_remainder, get_logger

logger = get_logger()


class SEIRModel(EpidemicModel):
    """SEIR model with optional infectiousness during the latent period.

    Force of infection: beta * r * (I + latent_infectivity * E) * S / N.
    With latent_infectivity = 0 this is the standard SEIR model.

    Config keys: N, beta, sigma, gamma, r, S0, E0, I0, R0, days, dt,
    latent_infectivity (optional, default 0.0).
    """

    def __init__(self, config=None):
        given = dict(config or {})
        cfg = {**SEIR_DEFAULTS, **given}
        if "S0" not in given:
            cfg["S0"] = default_remainder(
                cfg["N"],
                {"E0": cfg["E0"], "I0": cfg["I0"], "R0": cfg["R0"]},
                cfg["S0"],
            )
        validate_or_raise("SEIR", cfg)
        super().__init__("SEIR", cfg["N"], cfg["days"], cfg["dt"])
        self.transmission_rate = float(cfg["beta"])
        self.incubation_rate = float(cfg["sigma"])
        self.recovery_rate = float(cfg["gamma"])
        self.contact_rate = float(cfg["r"])
        self.latent_infectivity = float(cfg["latent_infectivity"])
        self.initial_susceptible = int(round(float(cfg["S0"])))
        self.initial_exposed = int(round(float(cfg["E0"])))
        self.initial_infectious = int(round(float(cfg["I0"])))
        self.initial_recovered = int(round(float(cfg["R0"])))
        self.basic_reproduction_number = self._basic_reproduction_number()

    def _basic_reproduction_number(self) -> float:
        """Next-generation estimate R0 = beta*r*(eps/sigma + 1/gamma)."""
        k = self.transmission_rate * self.contact_rate
        if k == 0.0:
            return 0.0
        if self.recovery_rate <= 0.0:
            return float("inf")
        latent_term = 0.0
        if self.latent_infectivity > 0.0:
            if self.incubation_rate <= 0.0:
                return float("inf")
            latent_term = self.latent_infectivity / self.incubation_rate
        return k * (latent_term + 1.0 / self.recovery_rate)

    def run_simulation(self):
        """Integrate the SEIR system.

        Returns:
            dict with "time", "S", "E", "I", "R" arrays and "R0_basic" (float).
        """
        beta_eff = self.transmission_rate * self.contact_rate
        sigma = self.incubation_rate
        gamma = self.recovery_rate
        eps = self.latent_infectivity
        population = float(self.N)

        def rhs(y):
            s_count, e_count, i_count, _ = y
            force = beta_eff * (i_count + eps * e_count) * s_count / population
            return np.array(
                [
                    -force,
                    force - sigma * e_count,
                    sigma * e_count - gamma * i_count,
                    gamma * i_count,
                ]
            )

        y0 = [
            self.initial_susceptible,
            self.initial_exposed,
            self.initial_infectious,
            self.initial_recovered,
        ]
        out = self._integrate(rhs, y0)
        check_population_conservation(out.sum(axis=1), self.N, logger=logger)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": out[:, 0],
            "E": out[:, 1],
            "I": out[:, 2],
            "R": out[:, 3],
            "R0_basic": self.basic_reproduction_number,
        }
