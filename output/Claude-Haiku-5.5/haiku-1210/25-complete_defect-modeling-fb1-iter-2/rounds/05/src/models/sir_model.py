"""Susceptible-Infectious-Recovered (SIR) model."""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import numpy as np

from .base import EpidemicModel, merge_config, to_float

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,   # defaults to N - I0 - R0
    "I0": 1,
    "R0": 0,      # initial recovered count
    "days": 100,
    "dt": 0.1,
}


class SIRModel(EpidemicModel):
    """SIR model: dS = -beta*S*I/N, dI = beta*S*I/N - gamma*I, dR = gamma*I."""

    def __init__(self, config: Optional[Mapping[str, Any]] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        population = cfg["N"]
        super().__init__("SIR", population, cfg["days"], cfg["dt"])
        self.beta = to_float(cfg["beta"], "beta", minimum=0.0)
        self.gamma = to_float(cfg["gamma"], "gamma", minimum=0.0, inclusive=False)
        self.initial_infectious = to_float(cfg["I0"], "I0", minimum=0.0)
        self.initial_recovered = to_float(cfg["R0"], "R0 (initial recovered)", minimum=0.0)
        if cfg["S0"] is None:
            self.initial_susceptible = self.N - self.initial_infectious - self.initial_recovered
        else:
            self.initial_susceptible = to_float(cfg["S0"], "S0", minimum=0.0)
        total = self.initial_susceptible + self.initial_infectious + self.initial_recovered
        if abs(total - self.N) > 1e-6 * max(1.0, self.N):
            raise ValueError(f"S0 + I0 + R0 must equal N ({total} != {self.N})")
        self.basic_reproduction_number = self.beta / self.gamma
        # Alias matching the domain model attribute name.
        self.basicReproductionNumber = self.basic_reproduction_number

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        s, i, _ = y
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Integrate the SIR equations.

        Returns
        -------
        dict
            ``"S"``, ``"I"``, ``"R"`` arrays (one value per day, day 0 to ``days``)
            plus ``"time"``.
        """
        y = self._integrate(
            self._rhs,
            [self.initial_susceptible, self.initial_infectious, self.initial_recovered],
        )
        return {
            "time": self._time_axis(),
            "S": y[:, 0].copy(),
            "I": y[:, 1].copy(),
            "R": y[:, 2].copy(),
        }
