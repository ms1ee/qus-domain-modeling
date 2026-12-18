"""SIR (Susceptible-Infectious-Recovered) model with parameter diagnostics.

Equations: dS/dt = -beta*S*I/N, dI/dt = beta*S*I/N - gamma*I, dR/dt = gamma*I.
The basic reproduction number is R0 = beta / gamma.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional

import numpy as np

from .common import rk4_integrate

DEFAULT_CONFIG: Dict[str, object] = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}

_NUMERIC_KEYS = ("N", "beta", "gamma", "I0", "R0", "days", "dt")


def _as_number(name: str, value, problems: List[str]) -> Optional[float]:
    """Convert a configuration value to float, recording a problem on failure."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        problems.append(f"invalid value for '{name}': {value!r} is not a number")
        return None
    if not math.isfinite(number):
        problems.append(f"invalid value for '{name}': {value!r} is not finite")
        return None
    return number


def diagnose_sir_config(config: Optional[Dict[str, object]] = None) -> List[str]:
    """Return a list of human-readable parameter problems (empty if valid).

    Detected anomaly types: non-numeric/non-finite values, abnormal population,
    negative or zero-valued rates (including gamma=0), abnormal initial
    conditions (negative or inconsistent counts), out-of-range values and
    incorrect time parameters.
    """
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(config or {})
    problems: List[str] = []
    values = {key: _as_number(key, cfg[key], problems) for key in _NUMERIC_KEYS}
    s0 = None
    if cfg["S0"] is not None:
        s0 = _as_number("S0", cfg["S0"], problems)

    n_pop = values["N"]
    beta = values["beta"]
    gamma = values["gamma"]
    i0 = values["I0"]
    r0 = values["R0"]
    days = values["days"]
    dt = values["dt"]

    if n_pop is not None and n_pop <= 0:
        problems.append(f"abnormal population value: N must be positive, got {n_pop:g}")
    if beta is not None and beta < 0:
        problems.append(f"negative transmission rate: beta must be >= 0, got {beta:g}")
    if gamma is not None:
        if gamma == 0:
            problems.append(
                "gamma=0: recovery rate must be positive because R0 = beta/gamma is undefined"
            )
        elif gamma < 0:
            problems.append(f"negative recovery rate: gamma must be > 0, got {gamma:g}")
    if i0 is not None and i0 < 0:
        problems.append(f"abnormal initial condition: I0 must be non-negative, got {i0:g}")
    if r0 is not None and r0 < 0:
        problems.append(f"abnormal initial condition: R0 must be non-negative, got {r0:g}")
    if s0 is not None and s0 < 0:
        problems.append(f"abnormal initial condition: S0 must be non-negative, got {s0:g}")

    if n_pop is not None and n_pop > 0:
        if i0 is not None and i0 > n_pop:
            problems.append(f"out-of-range parameter: I0={i0:g} exceeds population N={n_pop:g}")
        if r0 is not None and r0 > n_pop:
            problems.append(f"out-of-range parameter: R0={r0:g} exceeds population N={n_pop:g}")
        if s0 is None and i0 is not None and r0 is not None and i0 + r0 > n_pop:
            problems.append(
                f"abnormal initial conditions: I0+R0={i0 + r0:g} exceeds N={n_pop:g}"
            )
        if s0 is not None and i0 is not None and r0 is not None:
            total = s0 + i0 + r0
            if abs(total - n_pop) > 1e-6 * n_pop:
                problems.append(
                    f"abnormal initial conditions: S0+I0+R0={total:g} must equal N={n_pop:g}"
                )

    if days is not None and (days <= 0 or days != int(days)):
        problems.append(f"incorrect time parameter: days must be a positive integer, got {days:g}")
    if dt is not None and not 0.0 < dt <= 1.0:
        problems.append(f"incorrect time parameter: dt must satisfy 0 < dt <= 1, got {dt:g}")
    return problems


class SIRModel:
    """Deterministic SIR model integrated with RK4."""

    def __init__(self, config: Optional[Dict[str, object]] = None) -> None:
        problems = diagnose_sir_config(config)
        if problems:
            raise ValueError("invalid SIR configuration: " + "; ".join(problems))
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.I0 = float(cfg["I0"])
        self.R0_init = float(cfg["R0"])
        if cfg["S0"] is not None:
            self.S0 = float(cfg["S0"])
        else:
            self.S0 = self.N - self.I0 - self.R0_init
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        self.config = cfg

    def basic_reproduction_number(self) -> float:
        """Return R0 = beta / gamma (gamma is validated to be positive)."""
        if self.gamma == 0:
            raise ValueError("gamma=0: basic reproduction number R0 = beta/gamma is undefined")
        return self.beta / self.gamma

    def _rhs(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        susceptible, infected, _recovered = y
        infection = self.beta * susceptible * infected / self.N
        return np.array([-infection, infection - self.gamma * infected, self.gamma * infected])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the simulation and return daily S, I and R values."""
        trajectory = rk4_integrate(
            self._rhs, [self.S0, self.I0, self.R0_init], self.days, self.dt
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": trajectory[:, 0],
            "I": trajectory[:, 1],
            "R": trajectory[:, 2],
        }
