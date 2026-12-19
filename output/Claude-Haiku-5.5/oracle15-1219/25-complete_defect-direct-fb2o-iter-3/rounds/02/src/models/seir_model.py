"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

The continuous model is solved with a tight-tolerance adaptive Runge-Kutta
solver (DOP853) and sampled once per day:
    dS/dt = -beta*S*I/N
    dE/dt =  beta*S*I/N - sigma*E
    dI/dt =  sigma*E - gamma*I
    dR/dt =  gamma*I
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import numpy as np
from scipy.integrate import solve_ivp

from models.common import (check_number, check_population_split,
                           check_time_settings, merge_config)

# S0 = None means "S0 = N - E0 - I0 - R0", which equals N-1 for the PRD defaults.
DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
}


class SEIRModel:
    """SEIR model with mass-action incidence beta*S*I/N."""

    def __init__(self, config: Optional[Mapping[str, Any]] = None) -> None:
        """Create the model and validate its parameters.

        Raises:
            ValueError: on invalid parameters or inconsistent initial values.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.sigma = check_number("sigma", cfg["sigma"], minimum=0)
        self.gamma = check_number("gamma", cfg["gamma"], minimum=0, strict=True)
        self.E0 = check_number("E0", cfg["E0"], minimum=0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        self.R0 = check_number("R0", cfg["R0"], minimum=0)
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = check_number("S0", cfg["S0"], minimum=0)
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        check_population_split(self.N, {"S0": self.S0, "E0": self.E0,
                                        "I0": self.I0, "R0": self.R0})
        self.basic_reproduction_number = self.beta / self.gamma
        self.S: Optional[np.ndarray] = None
        self.E: Optional[np.ndarray] = None
        self.I: Optional[np.ndarray] = None
        self.R: Optional[np.ndarray] = None

    def _rhs(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the continuous SEIR equations."""
        s, e, i, r = y
        force = self.beta * s * i / self.N
        return np.array([
            -force,
            force - self.sigma * e,
            self.sigma * e - self.gamma * i,
            self.gamma * i,
        ])

    def _solve(self) -> np.ndarray:
        """Solve the ODE system and return the daily states (days+1 x 4).

        Raises:
            RuntimeError: if the solver fails.
        """
        t_eval = np.arange(self.days + 1, dtype=float)
        y0 = [self.S0, self.E0, self.I0, self.R0]
        sol = solve_ivp(self._rhs, (0.0, float(self.days)), y0, t_eval=t_eval,
                        method="DOP853", rtol=1e-10, atol=1e-10)
        if not sol.success or sol.y.shape[1] != t_eval.size:
            raise RuntimeError(f"SEIR integration failed: {sol.message}")
        return np.maximum(sol.y.T, 0.0)

    def run_simulation(self) -> Dict[str, Any]:
        """Solve the model and return daily S, E, I, R, the day axis and the basic R0."""
        traj = self._solve()
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.R = traj[:, 3].copy()
        return {
            "S": self.S.copy(),
            "E": self.E.copy(),
            "I": self.I.copy(),
            "R": self.R.copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
