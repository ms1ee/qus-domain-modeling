"""Validation helpers for parameters, time settings and simulation results.

Every problem is reported as a human-readable string so that callers can log
them or raise a single ValueError listing all issues at once.
"""

import math
from numbers import Real

import numpy as np

CONSERVATION_TOL = 1e-6


def is_real_number(value):
    """Return True when value is a finite real number (bool is rejected)."""
    if isinstance(value, bool) or not isinstance(value, Real):
        return False
    return math.isfinite(float(value))


def validate_params(model_name, params, nonneg_keys=(), positive_keys=(),
                    init_keys=(), prob_keys=(), population_key="N",
                    time_key="days", dt_key="dt"):
    """Check a parameter dictionary and return a list of error messages.

    Detected anomaly types:
      * missing or non-numeric parameters,
      * negative values for rates and counts,
      * out-of-range values (probabilities outside [0, 1], non-positive
        quantities that must be strictly positive),
      * abnormal population (N <= 0),
      * abnormal initial conditions (negative, or not summing to N),
      * incorrect time parameters (days not a positive integer, dt not in (0, 1]).
    """
    errors = []
    prefix = f"[{model_name}] "

    def valid(key):
        return key in params and is_real_number(params[key])

    required = []
    for group in (nonneg_keys, positive_keys, init_keys, prob_keys):
        required.extend(group)
    for key in (population_key, time_key, dt_key):
        if key is not None:
            required.append(key)

    seen = set()
    for key in required:
        if key in seen:
            continue
        seen.add(key)
        if params.get(key) is None:
            errors.append(f"{prefix}missing parameter '{key}'")
        elif not is_real_number(params[key]):
            errors.append(f"{prefix}parameter '{key}' must be a finite number, "
                          f"got {params[key]!r}")

    for key in nonneg_keys:
        if valid(key) and params[key] < 0:
            errors.append(f"{prefix}negative value: '{key}' must be >= 0, "
                          f"got {params[key]}")
    for key in positive_keys:
        if valid(key) and params[key] <= 0:
            errors.append(f"{prefix}out-of-range value: '{key}' must be > 0, "
                          f"got {params[key]}")
    for key in prob_keys:
        if valid(key) and not 0 <= params[key] <= 1:
            errors.append(f"{prefix}out-of-range value: '{key}' must lie in [0, 1], "
                          f"got {params[key]}")

    if population_key is not None and valid(population_key) \
            and params[population_key] <= 0:
        errors.append(f"{prefix}abnormal population: '{population_key}' must be "
                      f"positive, got {params[population_key]}")

    for key in init_keys:
        if valid(key) and params[key] < 0:
            errors.append(f"{prefix}abnormal initial condition: '{key}' must be >= 0, "
                          f"got {params[key]}")
    if (population_key is not None and init_keys and valid(population_key)
            and params[population_key] > 0 and all(valid(k) for k in init_keys)):
        total = sum(params[k] for k in init_keys)
        n_pop = params[population_key]
        if abs(total - n_pop) > CONSERVATION_TOL * max(1.0, abs(n_pop)):
            errors.append(f"{prefix}abnormal initial conditions: "
                          f"{' + '.join(init_keys)} = {total} but population "
                          f"{population_key} = {n_pop}")

    if time_key is not None and valid(time_key):
        days = params[time_key]
        if days <= 0 or not float(days).is_integer():
            errors.append(f"{prefix}incorrect time parameter: '{time_key}' must be a "
                          f"positive integer, got {days}")
    if dt_key is not None and valid(dt_key) and not 0 < params[dt_key] <= 1:
        errors.append(f"{prefix}incorrect time parameter: '{dt_key}' must lie in "
                      f"(0, 1], got {params[dt_key]}")
    return errors


def raise_if_invalid(model_name, errors):
    """Raise ValueError listing all validation errors, if there are any."""
    if errors:
        raise ValueError(f"Invalid {model_name} parameters: " + "; ".join(errors))


def fill_susceptible(cfg, user_cfg, other_keys, population_key="N", s_key="S0"):
    """Derive S0 = N - sum(other initial compartments) when the user omitted S0."""
    if s_key in user_cfg:
        return
    values = [cfg.get(population_key)] + [cfg.get(k) for k in other_keys]
    if all(is_real_number(v) for v in values):
        cfg[s_key] = cfg[population_key] - sum(cfg[k] for k in other_keys)


def check_result_consistency(result, population, keys, tol=1e-3):
    """Check result arrays for finiteness, negativity and population conservation."""
    issues = []
    arrays = []
    for key in keys:
        if key not in result:
            issues.append(f"missing result series '{key}'")
            continue
        arr = np.asarray(result[key], dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"non-finite values in '{key}'")
        if arr.size and np.min(arr) < -tol * population:
            issues.append(f"negative values in '{key}' (min {np.min(arr):.4g})")
        arrays.append(arr)
    if arrays and len(arrays) == len(keys) and all(a.shape == arrays[0].shape for a in arrays):
        total = np.sum(arrays, axis=0)
        deviation = float(np.max(np.abs(total - population)))
        if deviation > tol * population:
            issues.append(f"population not conserved: max deviation {deviation:.4g}")
    return issues
