"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

from __future__ import annotations

import math
import time

import numpy as np

from config import SEIR_PARAMS
from models.common import current_params, fill_initial_condition, merge_config, rk4_integrate
from validation import ParameterValidator, ValidationError, raise_on_errors


class SEIRModel:
    """SEIR model with optional infectiousness during the latent (E) period.

    dS = -lam*S, dE = lam*S - sigma*E, dI = sigma*E - gamma*I, dR = gamma*I
    with lam = beta*r*(I + k*E)/N, where k = latent_infectivity when
    includes_latent_infectiousness is True and k = 0 otherwise.
    """

    name = "SEIR"
    _KEYS = (
        "N",
        "beta",
        "sigma",
        "gamma",
        "r",
        "S0",
        "E0",
        "I0",
        "R0",
        "days",
        "dt",
        "includes_latent_infectiousness",
        "latent_infectivity",
    )

    def __init__(self, config=None):
        self.config = merge_config(SEIR_PARAMS, config)
        fill_initial_condition(self.config, config or {}, "S0", "N", ("E0", "I0", "R0"))
        for key, value in self.config.items():
            setattr(self, key, value)
        self.includes_latent_infectiousness = bool(self.includes_latent_infectiousness)
        self.validate()
        self.R0_basic = self.compute_basic_reproduction_number()

    def validate(self) -> None:
        """Raise ValueError if any parameter is invalid."""
        params = current_params(self, self._KEYS)
        validator = ParameterValidator()
        errors = validator.validate(
            params,
            rates=("beta", "sigma", "gamma", "r"),
            initial=("S0", "E0", "I0", "R0"),
        )
        k = params["latent_infectivity"]
        if isinstance(k, (int, float)) and not isinstance(k, bool) and not 0 <= k <= 1:
            errors.append(
                ValidationError(
                    "latent_infectivity",
                    "OUT_OF_RANGE",
                    f"latent infectivity must lie in [0, 1], got {k:g}",
                )
            )
        raise_on_errors(errors)

    def compute_basic_reproduction_number(self) -> float:
        """Return R0 = beta*r/gamma (infinite when gamma = 0)."""
        if self.gamma == 0:
            return math.inf
        return float(self.beta) * float(self.r) / float(self.gamma)

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        s, e, i, _ = y[0], y[1], y[2], y[3]
        k = self.latent_infectivity if self.includes_latent_infectiousness else 0.0
        force = self.beta * self.r * (i + k * e) / self.N
        infection = force * s
        progression = self.sigma * e
        recovery = self.gamma * i
        return np.array([-infection, infection - progression, progression - recovery, recovery])

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays "S", "E", "I", "R", "time" and "R0_basic"."""
        start = time.perf_counter()
        self.validate()
        days = int(self.days)
        traj = rk4_integrate(self._rhs, [self.S0, self.E0, self.I0, self.R0], days, self.dt)
        return {
            "time": np.arange(days + 1),
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "R0_basic": self.R0_basic,
            "includes_latent_infectiousness": self.includes_latent_infectiousness,
            "runtime_seconds": time.perf_counter() - start,
        }
