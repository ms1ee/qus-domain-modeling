"""SI (Susceptible-Infectious) epidemic model."""

import numpy as np

from config import SI_DEFAULTS
from models.base import EpidemicModel
from parameter_validator import validate_or_raise
from utils import default_remainder


class SIModel(EpidemicModel):
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N.

    Config keys: N, beta, r, S0, I0, days, dt.
    """

    def __init__(self, config=None):
        given = dict(config or {})
        cfg = {**SI_DEFAULTS, **given}
        if "S0" not in given:
            cfg["S0"] = default_remainder(cfg["N"], {"I0": cfg["I0"]}, cfg["S0"])
        validate_or_raise("SI", cfg)
        super().__init__("SI", cfg["N"], cfg["days"], cfg["dt"])
        self.transmission_rate = float(cfg["beta"])
        self.contact_rate = float(cfg["r"])
        self.initial_susceptible = int(round(float(cfg["S0"])))
        self.initial_infectious = int(round(float(cfg["I0"])))

    def run_simulation(self):
        """Integrate the SI system.

        Returns:
            dict with "time", "S" and "I" numpy arrays (one value per day, day 0..days).
        """
        effective_rate = self.transmission_rate * self.contact_rate
        population = float(self.N)

        def rhs(y):
            s_count, i_count = y
            new_infections = effective_rate * s_count * i_count / population
            return np.array([-new_infections, new_infections])

        out = self._integrate(rhs, [self.initial_susceptible, self.initial_infectious])
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": out[:, 0],
            "I": out[:, 1],
        }
