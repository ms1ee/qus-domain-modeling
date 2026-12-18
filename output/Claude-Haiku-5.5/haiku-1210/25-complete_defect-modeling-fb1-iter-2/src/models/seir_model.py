"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import numpy as np

from .base import EpidemicModel, merge_config, to_float

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,   # defaults to N - E0 - I0 - R0 (= N - 1 with the defaults)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_infectiousness": False,
    "latent_infectivity": 0.5,
}


class SEIRModel(EpidemicModel):
    """SEIR model with optional infectiousness during the latent (exposed) period.

    dS = -beta*S*J/N, dE = beta*S*J/N - sigma*E, dI = sigma*E - gamma*I,
    dR = gamma*I, where J = I (+ latent_infectivity * E when latent
    infectiousness is enabled).
    """

    def __init__(self, config: Optional[Mapping[str, Any]] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        super().__init__("SEIR", cfg["N"], cfg["days"], cfg["dt"])
        self.transmissionRate = to_float(cfg["beta"], "beta", minimum=0.0)
        self.incubationRate = to_float(cfg["sigma"], "sigma", minimum=0.0, inclusive=False)
        self.recoveryRate = to_float(cfg["gamma"], "gamma", minimum=0.0, inclusive=False)
        self.latent_infectiousness = bool(cfg["latent_infectiousness"])
        self.latent_infectivity = to_float(cfg["latent_infectivity"], "latent infectivity", minimum=0.0)
        if self.latent_infectivity > 1.0:
            raise ValueError("latent infectivity must lie in [0, 1]")
        self.initial_exposed = to_float(cfg["E0"], "E0", minimum=0.0)
        self.initial_infectious = to_float(cfg["I0"], "I0", minimum=0.0)
        self.initial_recovered = to_float(cfg["R0"], "R0 (initial recovered)", minimum=0.0)
        if cfg["S0"] is None:
            self.initial_susceptible = self.N - self.initial_exposed - self.initial_infectious - self.initial_recovered
        else:
            self.initial_susceptible = to_float(cfg["S0"], "S0", minimum=0.0)
        total = (
            self.initial_susceptible
            + self.initial_exposed
            + self.initial_infectious
            + self.initial_recovered
        )
        if abs(total - self.N) > 1e-6 * max(1.0, self.N):
            raise ValueError(f"S0 + E0 + I0 + R0 must equal N ({total} != {self.N})")
        self.basic_reproduction_number = self.transmissionRate / self.recoveryRate

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        s, e, i, _ = y
        force = i
        if self.latent_infectiousness:
            force = i + self.latent_infectivity * e
        new_exposed = self.transmissionRate * s * force / self.N
        new_infectious = self.incubationRate * e
        recoveries = self.recoveryRate * i
        return np.array([-new_exposed, new_exposed - new_infectious, new_infectious - recoveries, recoveries])

    def run_simulation(self) -> Dict[str, Any]:
        """Integrate the SEIR equations.

        Returns
        -------
        dict
            ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"time"`` arrays (one value per
            day from day 0 to ``days``) and ``"R0_basic"`` (= beta / gamma).
        """
        y = self._integrate(
            self._rhs,
            [self.initial_susceptible, self.initial_exposed, self.initial_infectious, self.initial_recovered],
        )
        return {
            "time": self._time_axis(),
            "S": y[:, 0].copy(),
            "E": y[:, 1].copy(),
            "I": y[:, 2].copy(),
            "R": y[:, 3].copy(),
            "R0_basic": float(self.basic_reproduction_number),
        }
