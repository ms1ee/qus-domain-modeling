"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

    dS/dt = -beta * r * S * (I + k * E) / N
    dE/dt =  beta * r * S * (I + k * E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``k`` (``exposed_infectiousness``) is 0 for the standard model, i.e. exposed
individuals are not infectious. Setting it to a positive value makes the
latent period infectious, which is used by the latent-period comparison.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from models.base import Model, merge_config
from models.ode_utils import integrate_daily
from models.sir_model import basic_reproduction_number
from models.validation import ParameterValidator

SEIR_DEFAULTS: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,  # None -> N - E0 - I0 - R0 (9999 for the PRD defaults)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "exposed_infectiousness": 0.0,
}


class SEIRModel(Model):
    """SEIR model with contact-based transmission and an incubation stage."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = merge_config(SEIR_DEFAULTS, config)
        validator = ParameterValidator()
        validator.check_population("N", cfg["N"])
        if cfg.get("S0") is None:
            try:
                cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
            except TypeError:
                cfg["S0"] = None  # reported by check_initial_conditions below
        validator.check_rate("beta", cfg["beta"])
        validator.check_rate("sigma", cfg["sigma"])
        validator.check_rate("gamma", cfg["gamma"])
        validator.check_rate("r", cfg["r"])
        validator.check_rate("exposed_infectiousness", cfg["exposed_infectiousness"], upper=1.0)
        validator.check_initial_conditions(
            cfg["N"],
            {"S0": cfg["S0"], "E0": cfg["E0"], "I0": cfg["I0"], "R0": cfg["R0"]},
        )
        validator.check_time(cfg["days"], cfg["dt"])
        validator.raise_if_invalid("SEIR")

        super().__init__("SEIR", cfg["days"])
        self.config = cfg
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.dt = float(cfg["dt"])
        self.exposed_infectiousness = float(cfg["exposed_infectiousness"])
        self.R0_basic = basic_reproduction_number(self.beta * self.r, self.gamma)

    def _derivatives(self, t: float, y) -> list:
        """Right-hand side of the SEIR equations."""
        susceptible, exposed, infectious, _recovered = y
        force = self.beta * self.r * susceptible * (
            infectious + self.exposed_infectiousness * exposed
        ) / self.N
        progression = self.sigma * exposed
        recovery = self.gamma * infectious
        return [-force, force - progression, progression - recovery, recovery]

    def run_simulation(self) -> dict:
        """Integrate the model.

        Returns
        -------
        dict
            ``"S"``, ``"E"``, ``"I"``, ``"R"``: arrays with one value per day,
            ``"time"``: array of day indices, ``"R0_basic"``: float (beta*r/gamma).
        """
        states = integrate_daily(
            self._derivatives,
            [self.S0, self.E0, self.I0, self.R0],
            self.simulation_days,
            self.dt,
        )
        days = self.simulation_days
        return {
            "S": states[:, 0],
            "E": states[:, 1],
            "I": states[:, 2],
            "R": states[:, 3],
            "time": list(range(days + 1)) and _time_array(days),
            "R0_basic": float(self.R0_basic),
        }


def _time_array(days: int):
    """Return the day indices 0..days as a float numpy array."""
    import numpy as np

    return np.arange(days + 1, dtype=float)
