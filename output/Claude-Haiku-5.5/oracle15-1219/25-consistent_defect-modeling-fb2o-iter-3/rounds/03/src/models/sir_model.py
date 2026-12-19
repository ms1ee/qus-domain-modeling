"""SIR (Susceptible-Infectious-Recovered) epidemic model."""

import numpy as np

from config import SIR_DEFAULTS
from models.base import EpidemicModel
from parameter_validator import validate_or_raise
from utils import check_population_conservation, default_remainder, get_logger

logger = get_logger()


class SIRModel(EpidemicModel):
    """SIR model with transmission rate beta and recovery rate gamma.

    Config keys: N, beta, gamma, S0, I0, R0 (initial recovered count), days, dt.
    The basic reproduction number is R0 = beta / gamma.
    """

    def __init__(self, config=None):
        given = dict(config or {})
        cfg = {**SIR_DEFAULTS, **given}
        if "S0" not in given:
            cfg["S0"] = default_remainder(
                cfg["N"], {"I0": cfg["I0"], "R0": cfg["R0"]}, cfg["S0"]
            )
        validate_or_raise("SIR", cfg)
        super().__init__("SIR", cfg["N"], cfg["days"], cfg["dt"])
        self.transmission_rate = float(cfg["beta"])
        self.recovery_rate = float(cfg["gamma"])
        self.initial_susceptible = int(round(float(cfg["S0"])))
        self.initial_infectious = int(round(float(cfg["I0"])))
        self.initial_recovered = int(round(float(cfg["R0"])))

        if self.recovery_rate == 0.0:
            logger.warning(
                "gamma = 0: no recovery, the SIR model reduces to the SI model; "
                "basic reproduction number is reported as infinity"
            )
        self.basic_reproduction_number = self._basic_reproduction_number()

    def _basic_reproduction_number(self) -> float:
        """Return beta/gamma, handling gamma = 0 without division by zero."""
        if self.recovery_rate > 0.0:
            return self.transmission_rate / self.recovery_rate
        if self.transmission_rate > 0.0:
            return float("inf")
        return 0.0

    def run_simulation(self):
        """Integrate the SIR system.

        Returns:
            dict with "time", "S", "I" and "R" numpy arrays (day 0..days).
        """
        beta = self.transmission_rate
        gamma = self.recovery_rate
        population = float(self.N)

        def rhs(y):
            s_count, i_count, _ = y
            new_infections = beta * s_count * i_count / population
            recoveries = gamma * i_count
            return np.array([-new_infections, new_infections - recoveries, recoveries])

        y0 = [self.initial_susceptible, self.initial_infectious, self.initial_recovered]
        out = self._integrate(rhs, y0)
        check_population_conservation(out.sum(axis=1), self.N, logger=logger)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": out[:, 0],
            "I": out[:, 1],
            "R": out[:, 2],
        }
