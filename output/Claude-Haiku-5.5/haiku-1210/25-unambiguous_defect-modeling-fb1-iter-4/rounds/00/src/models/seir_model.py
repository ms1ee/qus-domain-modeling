"""Classic SEIR (Susceptible-Exposed-Infectious-Recovered) model.

Force of infection: beta * r * S * (I + k * E) / N, where k is the relative
infectiousness of exposed (incubating) individuals (default 0: not infectious).

    dS/dt = -lambda
    dE/dt = lambda - sigma * E
    dI/dt = sigma * E - gamma * I
    dR/dt = gamma * I
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.common import (check_days, check_dt, check_non_negative,
                           check_positive, rk4_integrate, to_float)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 0.1,
    "exposed_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR epidemic model integrated with RK4."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = int(check_positive("N", cfg["N"]))
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.r = check_non_negative("r", cfg["r"])
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        self.exposed_infectiousness = check_non_negative(
            "exposed_infectiousness", cfg["exposed_infectiousness"])
        if cfg.get("S0") is None:
            self.S0 = float(self.N - self.E0 - self.I0 - self.R0)
        else:
            self.S0 = check_non_negative("S0", cfg["S0"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self._validate()

    def _validate(self) -> None:
        """Ensure the initial compartments fit inside the population."""
        total = self.S0 + self.E0 + self.I0 + self.R0
        if total > self.N:
            raise ValueError(f"initial compartments sum to {total}, exceeding N={self.N}")

    def basic_reproduction_number(self) -> float:
        """Return R0 = beta * r / gamma (infinite if gamma is zero)."""
        if self.gamma == 0:
            return float("inf")
        return self.beta * self.r / self.gamma

    def run_simulation(self) -> Dict[str, Any]:
        """Run the simulation.

        Returns arrays "S", "E", "I", "R", "time" and the float "R0_basic".
        """
        self._validate()
        rate = self.beta * self.r / self.N
        k = self.exposed_infectiousness
        sigma, gamma = self.sigma, self.gamma

        def deriv(y: np.ndarray) -> np.ndarray:
            s, e, i = y[0], y[1], y[2]
            force = rate * s * (i + k * e)
            return np.array([-force,
                             force - sigma * e,
                             sigma * e - gamma * i,
                             gamma * i])

        history = rk4_integrate(deriv, [self.S0, self.E0, self.I0, self.R0],
                                self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": history[:, 0],
            "E": history[:, 1],
            "I": history[:, 2],
            "R": history[:, 3],
            "R0_basic": float(self.basic_reproduction_number()),
        }
