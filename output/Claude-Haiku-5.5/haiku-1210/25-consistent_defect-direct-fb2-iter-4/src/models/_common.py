"""Shared helpers for the epidemic models: config merging, validation and ODE integration."""

import math

import numpy as np
from scipy.integrate import odeint


def merge_config(defaults, config):
    """Return a copy of ``defaults`` updated with ``config``; ``None`` means use defaults."""
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise ValueError("config must be a dict or None, got %s" % type(config).__name__)
    merged = dict(defaults)
    merged.update(config)
    return merged


def is_real_number(value):
    """Return True for finite int/float values (booleans are rejected)."""
    if isinstance(value, bool) or not isinstance(value, (int, float, np.integer, np.floating)):
        return False
    return math.isfinite(float(value))


def derive_susceptible(cfg, others):
    """Set cfg['S0'] = N - sum(others) when S0 was not given explicitly (None)."""
    if cfg.get("S0") is not None:
        return
    values = [cfg.get(key) for key in others]
    if is_real_number(cfg.get("N")) and all(is_real_number(v) for v in values):
        cfg["S0"] = cfg["N"] - sum(values)


def check_rates(rates, errors):
    """Check that every rate is a finite, non-negative number."""
    for name, value in rates.items():
        if not is_real_number(value):
            errors.append("invalid parameter: %s must be a finite number, got %r" % (name, value))
        elif value < 0:
            errors.append("negative value: %s=%s must be non-negative" % (name, value))


def check_time_parameters(days, dt, errors):
    """Check the simulation length (positive integer days) and time step (1/dt integer, dt<=1)."""
    if not is_real_number(days) or float(days) <= 0 or not float(days).is_integer():
        errors.append("incorrect time parameter: days must be a positive integer, got %r" % (days,))
    if not is_real_number(dt) or float(dt) <= 0 or float(dt) > 1:
        errors.append("incorrect time parameter: dt must satisfy 0 < dt <= 1, got %r" % (dt,))
    elif abs(1.0 / float(dt) - round(1.0 / float(dt))) > 1e-9:
        errors.append("incorrect time parameter: 1/dt must be an integer, got dt=%r" % (dt,))


def check_population(N, compartments, errors):
    """Check total population N and initial compartments (non-negative, <= N, summing to N)."""
    if not is_real_number(N):
        errors.append("abnormal population: N must be a finite number, got %r" % (N,))
        return
    if N <= 0:
        errors.append("abnormal population: N must be positive, got %s" % N)
        return
    valid = True
    for name, value in compartments.items():
        if not is_real_number(value):
            errors.append("abnormal initial condition: %s0 must be a finite number, got %r"
                          % (name, value))
            valid = False
        elif value < 0:
            errors.append("negative value: initial %s0=%s is negative" % (name, value))
            valid = False
        elif value > N:
            errors.append("out-of-range: initial %s0=%s exceeds population N=%s" % (name, value, N))
            valid = False
    if valid:
        total = sum(compartments.values())
        if abs(total - N) > 1e-6 * N:
            errors.append("abnormal initial conditions: sum of initial compartments %s != N=%s"
                          % (total, N))


def raise_on_errors(model_name, errors):
    """Raise ValueError listing all detected parameter problems."""
    if errors:
        raise ValueError("Invalid %s parameters: %s" % (model_name, "; ".join(errors)))


def time_grid(days, dt):
    """Return (t, daily_index): fine time grid in days and indices of the daily samples."""
    steps = int(round(1.0 / dt))
    n_steps = int(round(days)) * steps
    t = np.arange(n_steps + 1) / steps
    daily_index = np.arange(0, n_steps + 1, steps)
    return t, daily_index


def integrate_ode(rhs, y0, days, dt, args=()):
    """Integrate ``rhs`` with odeint and return states sampled once per day.

    Returns an array of shape (days + 1, n_compartments). Negative numerical
    values are clipped to zero.
    """
    t, daily_index = time_grid(int(days), float(dt))
    solution = odeint(rhs, np.asarray(y0, dtype=float), t, args=args)
    solution = np.clip(solution, 0.0, None)
    return solution[daily_index]
