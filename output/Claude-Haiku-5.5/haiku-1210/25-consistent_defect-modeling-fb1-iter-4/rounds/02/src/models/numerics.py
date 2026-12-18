"""Shared numerical utilities for the deterministic compartmental models."""

import numpy as np


def merge_config(defaults, config, s0_others=()):
    """Return a configuration dictionary: defaults overridden by ``config``.

    If the caller supplies a configuration but omits ``S0``, the susceptible
    count is derived as N minus the sum of the other initial compartments
    listed in ``s0_others``, so that the initial state stays consistent.
    """
    cfg = dict(defaults)
    if config:
        cfg.update(config)
        if "S0" not in config:
            cfg["S0"] = cfg["N"] - sum(cfg[key] for key in s0_others)
    return cfg


def rk4_integrate(deriv, y0, days, dt):
    """Integrate an autonomous ODE system with a fixed-step RK4 scheme.

    Parameters
    ----------
    deriv : callable
        Function ``deriv(y) -> ndarray`` returning dy/dt.
    y0 : array-like
        Initial state vector.
    days : int
        Number of simulated days.
    dt : float
        Time step in days, 0 < dt <= 1. The step is rounded so that an
        integer number of steps fits into one day.

    Returns
    -------
    ndarray
        Array of shape (days + 1, len(y0)); row d holds the state at day d.
    """
    days = int(days)
    steps_per_day = max(1, int(round(1.0 / dt)))
    h = 1.0 / steps_per_day
    n_total = days * steps_per_day

    y = np.asarray(y0, dtype=float).copy()
    out = np.empty((days + 1, y.size), dtype=float)
    out[0] = y

    for step in range(1, n_total + 1):
        k1 = deriv(y)
        k2 = deriv(y + 0.5 * h * k1)
        k3 = deriv(y + 0.5 * h * k2)
        k4 = deriv(y + h * k3)
        y = y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        if step % steps_per_day == 0:
            out[step // steps_per_day] = y
    return out
