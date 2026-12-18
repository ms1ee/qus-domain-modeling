"""Validation utilities: parameter checks, input integrity and result consistency."""

from __future__ import annotations

import math
from numbers import Real
from typing import Any, Dict, List, Mapping

import numpy as np
import pandas as pd

MAX_POPULATION = 1e10
MAX_BETA = 10.0
MAX_GAMMA = 1.0
REQUIRED_FIELDS = ("date", "cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")


def to_float(value: Any):
    """Convert a real finite number to float; return None otherwise (no errors recorded)."""
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def check_number(name: str, value: Any, errors: List[str]):
    """Verify that ``value`` is a finite real number; record an error otherwise."""
    if isinstance(value, bool) or not isinstance(value, Real):
        errors.append(f"{name} must be a real number, got {value!r} (type error)")
        return None
    number = float(value)
    if not math.isfinite(number):
        errors.append(f"{name} must be finite, got {number}")
        return None
    return number


def check_population(population: Any, errors: List[str]):
    """Population must be positive and within the supported range."""
    n = check_number("population N", population, errors)
    if n is None:
        return None
    if n <= 0:
        errors.append(f"abnormal population value: N must be positive, got {n:g}")
    elif n > MAX_POPULATION:
        errors.append(f"population N={n:g} is out of range (maximum {MAX_POPULATION:g})")
    return n


def check_rate(name: str, value: Any, errors: List[str], *,
               allow_zero: bool = True, upper=None):
    """Rate-type parameter: non-negative (optionally strictly positive) and bounded."""
    v = check_number(name, value, errors)
    if v is None:
        return None
    if v < 0:
        errors.append(f"{name} must not be negative, got {v:g} (negative value)")
    elif v == 0 and not allow_zero:
        errors.append(f"{name} must be greater than 0, got 0")
    elif upper is not None and v > upper:
        errors.append(f"{name}={v:g} is out of range [0, {upper:g}]")
    return v


def check_gamma(value: Any, errors: List[str], name: str = "recovery rate gamma"):
    """Recovery rate: must be > 0 because R0 = beta/gamma divides by it."""
    g = check_number(name, value, errors)
    if g is None:
        return None
    if g < 0:
        errors.append(f"{name} must not be negative, got {g:g} (negative value)")
    elif g == 0:
        errors.append(f"{name} is 0: the basic reproduction number beta/gamma is undefined "
                      "(division by zero); gamma must be greater than 0")
    elif g > MAX_GAMMA:
        errors.append(f"{name}={g:g} is out of range (0, {MAX_GAMMA:g}]")
    return g


def check_initial_conditions(population: Any, comps: Mapping[str, Any], errors: List[str]) -> None:
    """Initial compartments must be non-negative and sum to the population."""
    total = 0.0
    complete = True
    for name, raw in comps.items():
        value = check_number(f"initial condition {name}", raw, errors)
        if value is None:
            complete = False
        elif value < 0:
            errors.append(f"abnormal initial condition {name}: must not be negative, got {value:g}")
            complete = False
        else:
            total += value
    n = to_float(population)
    if complete and n is not None and n > 0 and abs(total - n) > 1e-6 * max(1.0, n):
        errors.append(f"abnormal initial conditions: {' + '.join(comps)} sum to {total:g}, "
                      f"which does not equal population N = {n:g}")


def check_time(days: Any, dt: Any, errors: List[str]) -> None:
    """Simulation length must be a positive integer; dt must lie in (0, 1] day."""
    d = check_number("simulation length days", days, errors)
    if d is not None and (d <= 0 or d != math.floor(d)):
        errors.append(f"incorrect time parameter: days must be a positive integer, got {d:g}")
    t = check_number("time step dt", dt, errors)
    if t is not None:
        if t <= 0:
            errors.append(f"incorrect time parameter: dt must be positive, got {t:g}")
        elif t > 1.0:
            errors.append(f"incorrect time parameter: dt must not exceed 1 day, got {t:g}")


def raise_if_errors(model_name: str, errors: List[str]) -> None:
    """Raise a ValueError listing every detected problem."""
    if errors:
        raise ValueError(f"Invalid {model_name} parameters: " + "; ".join(errors))


def validate_si_config(cfg: Mapping[str, Any]) -> None:
    """Validate SI model parameters."""
    errors: List[str] = []
    check_population(cfg.get("N"), errors)
    check_rate("transmission rate beta", cfg.get("beta"), errors, upper=MAX_BETA)
    check_rate("contact rate r", cfg.get("r"), errors)
    check_initial_conditions(cfg.get("N"), {"S0": cfg.get("S0"), "I0": cfg.get("I0")}, errors)
    check_time(cfg.get("days"), cfg.get("dt"), errors)
    raise_if_errors("SI", errors)


def validate_sir_config(cfg: Mapping[str, Any]) -> None:
    """Validate SIR model parameters (gamma = 0 and negative beta are rejected)."""
    errors: List[str] = []
    check_population(cfg.get("N"), errors)
    check_rate("transmission rate beta", cfg.get("beta"), errors, upper=MAX_BETA)
    check_gamma(cfg.get("gamma"), errors)
    check_initial_conditions(cfg.get("N"),
                             {"S0": cfg.get("S0"), "I0": cfg.get("I0"), "R0": cfg.get("R0")},
                             errors)
    check_time(cfg.get("days"), cfg.get("dt"), errors)
    raise_if_errors("SIR", errors)


def validate_seir_config(cfg: Mapping[str, Any]) -> None:
    """Validate SEIR model parameters."""
    errors: List[str] = []
    check_population(cfg.get("N"), errors)
    check_rate("transmission rate beta", cfg.get("beta"), errors, upper=MAX_BETA)
    check_rate("incubation-to-infection rate sigma", cfg.get("sigma"), errors, allow_zero=False)
    check_gamma(cfg.get("gamma"), errors)
    check_rate("contact rate r", cfg.get("r"), errors)
    eps = check_number("latent infectiousness", cfg.get("latent_infectiousness", 0.0), errors)
    if eps is not None and not (0.0 <= eps <= 1.0):
        errors.append(f"latent infectiousness must lie in [0, 1], got {eps:g}")
    check_initial_conditions(cfg.get("N"),
                             {"S0": cfg.get("S0"), "E0": cfg.get("E0"),
                              "I0": cfg.get("I0"), "R0": cfg.get("R0")}, errors)
    check_time(cfg.get("days"), cfg.get("dt"), errors)
    raise_if_errors("SEIR", errors)


def validate_isolation_config(cfg: Mapping[str, Any]) -> None:
    """Validate the seven-state isolation SEIR model parameters."""
    errors: List[str] = []
    check_population(cfg.get("N"), errors)
    check_rate("transmission rate beta", cfg.get("beta"), errors, upper=MAX_BETA)
    check_rate("incubation-to-infection rate sigma", cfg.get("sigma"), errors)
    check_rate("recovery rate gamma", cfg.get("gamma"), errors)
    for key in ("q", "deltaI", "gammaI", "lambda_val", "deltaH", "alpha"):
        check_rate(f"rate {key}", cfg.get(key), errors)
    keys = ("S0", "E0", "I0", "Sq0", "Eq0", "H0", "R0")
    check_initial_conditions(cfg.get("N"), {k: cfg.get(k) for k in keys}, errors)
    check_time(cfg.get("days"), cfg.get("dt"), errors)
    raise_if_errors("isolation SEIR", errors)


def validate_spatial_config(cfg: Mapping[str, Any]) -> None:
    """Validate spatial Brownian model parameters."""
    errors: List[str] = []
    grid = check_number("grid_size", cfg.get("grid_size"), errors)
    if grid is not None and grid <= 0:
        errors.append(f"grid_size must be positive, got {grid:g}")
    n = check_number("num_individuals", cfg.get("num_individuals"), errors)
    if n is not None and (n <= 0 or n != math.floor(n)):
        errors.append(f"num_individuals must be a positive integer, got {n:g}")
    check_rate("Brownian motion intensity sigma", cfg.get("sigma"), errors)
    check_rate("transmission probability beta", cfg.get("beta"), errors, upper=1.0)
    check_rate("transmission distance threshold", cfg.get("transmission_distance"),
               errors, allow_zero=False)
    check_rate("E->I rate sigma_rate", cfg.get("sigma_rate"), errors)
    check_rate("recovery rate gamma", cfg.get("gamma"), errors)
    check_rate("exposed isolation rate v1", cfg.get("v1"), errors)
    check_rate("infectious isolation rate v2", cfg.get("v2"), errors)
    check_rate("isolation duration", cfg.get("isolation_duration"), errors, allow_zero=False)
    k = check_number("initial_infected", cfg.get("initial_infected"), errors)
    if k is not None and (k < 0 or k != math.floor(k) or (n is not None and k > n)):
        errors.append(f"initial_infected must be an integer between 0 and num_individuals, got {k:g}")
    check_time(cfg.get("days"), cfg.get("dt"), errors)
    raise_if_errors("spatial Brownian", errors)


def check_input_integrity(df: Any, required=REQUIRED_FIELDS) -> List[str]:
    """Return a list of human-readable integrity problems of a raw data table."""
    issues: List[str] = []
    if df is None:
        return ["no data loaded"]
    if df.empty:
        return ["data table is empty"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        issues.append(f"missing key fields: {', '.join(missing)}")
    if "date" in df.columns:
        dates = pd.to_datetime(df["date"], errors="coerce")
        bad_dates = int(dates.isna().sum())
        if bad_dates:
            issues.append(f"{bad_dates} rows have an invalid date")
        duplicates = int(dates.dropna().duplicated().sum())
        if duplicates:
            issues.append(f"{duplicates} duplicated dates")
    for col in required:
        if col == "date" or col not in df.columns:
            continue
        values = pd.to_numeric(df[col], errors="coerce")
        bad = int(values.isna().sum())
        if bad:
            issues.append(f"{col}: {bad} missing or non-numeric values")
        if (values < 0).any():
            issues.append(f"{col}: contains negative values")
        if (values.diff().dropna() < 0).any():
            issues.append(f"{col}: cumulative series decreases at some dates")
    return issues


def check_result_consistency(arrays: Mapping[str, Any], population: float,
                             rel_tol: float = 1e-3) -> List[str]:
    """Check finiteness, non-negativity, equal lengths and population conservation."""
    issues: List[str] = []
    compartments: Dict[str, np.ndarray] = {
        k: np.asarray(v, dtype=float) for k, v in arrays.items() if k != "time"
    }
    if not compartments:
        return ["no compartments supplied"]
    lengths = {len(v) for v in compartments.values()}
    if len(lengths) > 1:
        issues.append("compartment arrays have different lengths")
    for name, arr in compartments.items():
        if not np.all(np.isfinite(arr)):
            issues.append(f"{name} contains non-finite values")
        elif arr.size and arr.min() < -rel_tol * max(abs(population), 1.0):
            issues.append(f"{name} has negative values (min {arr.min():.4g})")
    if population and len(lengths) == 1:
        total = np.sum(list(compartments.values()), axis=0)
        deviation = float(np.max(np.abs(total - population)))
        if deviation > rel_tol * abs(population):
            issues.append(f"compartments do not sum to the population (max deviation {deviation:.4g})")
    return issues
