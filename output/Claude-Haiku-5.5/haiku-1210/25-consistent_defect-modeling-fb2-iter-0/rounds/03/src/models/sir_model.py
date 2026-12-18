"""Susceptible-Infectious-Recovered (SIR) model.

Equations (Euler integration with step dt):
    dS/dt = -beta * S * I / N
    dI/dt = +beta * S * I / N - gamma * I
    dR/dt = +gamma * I
Basic reproduction number: R0 = beta / gamma.
"""

import logging
from collections.abc import Mapping

import numpy as np

from models.common import merge_config, steps_per_day
from parameter_validator import ParameterValidator, is_finite_number

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


def _derive_initial_susceptible(config):
    """If S0 is not supplied, derive it as N - I0 - R0 so that the defaults scale with N."""
    if config is None:
        return None
    if not isinstance(config, Mapping):
        return config
    if "S0" in config:
        return dict(config)
    user = dict(config)
    n_pop = user.get("N", DEFAULT_CONFIG["N"])
    i0 = user.get("I0", DEFAULT_CONFIG["I0"])
    r0 = user.get("R0", DEFAULT_CONFIG["R0"])
    if is_finite_number(n_pop) and is_finite_number(i0) and is_finite_number(r0):
        user["S0"] = float(n_pop) - float(i0) - float(r0)
    return user


class SIRModel:
    """SIR model with parameter validation and edge-case handling."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, _derive_initial_susceptible(config))
        validator = ParameterValidator()
        if not validator.validate_sir(cfg):
            raise ValueError("invalid SIR parameters: " + "; ".join(validator.errorMessages))
        for message in validator.warnings:
            logger.warning(message)

        self.name = "SIR"
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.initial_recovered = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.simulationDays = self.days
        self.dt = float(cfg["dt"])
        self.steps_per_day = steps_per_day(self.dt)

    @property
    def basic_reproduction_number(self) -> float:
        """Basic reproduction number R0 = beta / gamma, with gamma=0 handled safely.

        With gamma=0 (no recovery) the number is infinite when beta > 0 and 0 when beta = 0.
        """
        if self.gamma == 0:
            return float("inf") if self.beta > 0 else 0.0
        return self.beta / self.gamma

    @property
    def basicReproductionNumber(self) -> float:
        """Camel-case alias of basic_reproduction_number (domain model attribute name)."""
        return self.basic_reproduction_number

    def run_simulation(self) -> dict:
        """Integrate the SIR model.

        Returns a dict with numpy arrays "S", "I", "R", one value per day
        from day 0 to ``days`` (inclusive).
        """
        h = 1.0 / self.steps_per_day
        s_val, i_val, r_val = self.S0, self.I0, self.initial_recovered
        s_out = np.empty(self.days + 1, dtype=float)
        i_out = np.empty(self.days + 1, dtype=float)
        r_out = np.empty(self.days + 1, dtype=float)
        s_out[0], i_out[0], r_out[0] = s_val, i_val, r_val
        for day in range(1, self.days + 1):
            for _ in range(self.steps_per_day):
                new_inf = min(self.beta * s_val * i_val / self.N * h, s_val)
                new_rec = min(self.gamma * i_val * h, i_val)
                s_val -= new_inf
                i_val += new_inf - new_rec
                r_val += new_rec
            s_out[day], i_out[day], r_out[day] = s_val, i_val, r_val
        logger.info("SIR simulation finished: %d days, R0=%s",
                    self.days, self.basic_reproduction_number)
        return {"S": s_out, "I": i_out, "R": r_out}
