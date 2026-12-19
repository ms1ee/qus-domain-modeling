"""Shared base class: configuration handling and numerical integration."""

from __future__ import annotations

import copy
import math
from typing import Any, Callable, Dict, List, Optional

import numpy as np


class BaseModel:
    """Common machinery for all compartmental and spatial models."""

    name: str = "BaseModel"
    DEFAULTS: Dict[str, Any] = {}

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        self.config: Dict[str, Any] = self.merge_config(self.DEFAULTS, config)
        self.validation_warnings: List[str] = []

    @staticmethod
    def merge_config(defaults: Dict[str, Any],
                     config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """Return a copy of ``defaults`` updated with ``config`` (None -> defaults)."""
        if config is None:
            return copy.deepcopy(defaults)
        if not isinstance(config, dict):
            raise ValueError(f"configuration must be a dict, got {type(config).__name__}")
        merged = copy.deepcopy(defaults)
        merged.update(config)
        return merged

    @staticmethod
    def derive_susceptible(cfg: Dict[str, Any], others: List[str]) -> None:
        """Set S0 = N - sum(others) when S0 is not given.

        If the value cannot be derived, S0 stays None and the validator reports it.
        """
        if cfg.get("S0") is None:
            try:
                cfg["S0"] = cfg["N"] - sum(cfg[k] for k in others)
            except (KeyError, TypeError):
                cfg["S0"] = None

    @staticmethod
    def steps_per_day(dt: float) -> int:
        """Number of integration sub-steps per simulated day for step ``dt``."""
        if dt is None or dt <= 0:
            raise ValueError(f"time step dt must be positive, got {dt}")
        return max(1, int(math.ceil(1.0 / float(dt) - 1e-9)))

    @classmethod
    def integrate(cls, rhs: Callable[[float, np.ndarray], np.ndarray],
                  y0, days: int, dt: float) -> np.ndarray:
        """Classic 4th-order Runge-Kutta integration sampled once per day.

        Returns an array of shape (days + 1, n_states).
        """
        steps = cls.steps_per_day(dt)
        h = 1.0 / steps
        n_days = int(days)
        y = np.asarray(y0, dtype=float).copy()
        out = np.empty((n_days + 1, y.size))
        out[0] = y
        t = 0.0
        for day in range(1, n_days + 1):
            for _ in range(steps):
                k1 = rhs(t, y)
                k2 = rhs(t + h / 2.0, y + h / 2.0 * k1)
                k3 = rhs(t + h / 2.0, y + h / 2.0 * k2)
                k4 = rhs(t + h, y + h * k3)
                y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
                t += h
            out[day] = y
        return out
