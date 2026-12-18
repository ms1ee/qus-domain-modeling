"""Helpers shared by the deterministic epidemic models."""

from __future__ import annotations

from typing import Callable, Mapping, Optional, Sequence

import numpy as np
from scipy.integrate import solve_ivp


def merge_config(defaults: Mapping[str, object], config: Optional[Mapping[str, object]]) -> dict:
    """Return a copy of ``defaults`` updated with ``config`` (``None`` keeps defaults)."""
    merged = dict(defaults)
    if config is not None:
        if not isinstance(config, Mapping):
            raise ValueError("model configuration must be a mapping (dict) or None")
        merged.update(config)
    return merged


def integrate_ode(rhs: Callable[[float, np.ndarray], Sequence[float]],
                  y0: Sequence[float], days: int, dt: float) -> np.ndarray:
    """Integrate ``rhs`` from day 0 to day ``days`` and sample once per day.

    The internal step size is limited by ``dt``. Returns an array of shape
    (len(y0), days + 1) with non-negative values.
    """
    t_eval = np.arange(int(days) + 1, dtype=float)
    solution = solve_ivp(rhs, (0.0, float(days)), np.asarray(y0, dtype=float),
                         t_eval=t_eval, method="LSODA", rtol=1e-8, atol=1e-10,
                         max_step=float(dt))
    if not solution.success:
        raise RuntimeError(f"ODE integration failed: {solution.message}")
    return np.clip(solution.y, 0.0, None)
