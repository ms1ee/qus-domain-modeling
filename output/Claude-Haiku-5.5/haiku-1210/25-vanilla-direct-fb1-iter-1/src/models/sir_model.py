"""Susceptible-Infectious-Recovered (SIR) model with parameter validation."""

from __future__ import annotations

import numpy as np

from models.base import integrate_rk4, merge_config, to_finite_float

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
    "days": 100, "dt": 1,
}
PARAMETER_KEYS = ("N", "beta", "gamma", "S0", "I0", "R0")
MAX_RATE = 10.0  # maximum plausible per-day rate used by the out-of-range check


def _check_days(value, errors):
    number = to_finite_float(value)
    if number is None:
        errors.append(f"[incorrect time parameter] days = {value!r} is not a finite number")
        return None
    if number <= 0:
        errors.append(f"[incorrect time parameter] days = {number:g} must be positive")
        return None
    if number != int(number):
        errors.append(f"[incorrect time parameter] days = {number:g} must be an integer")
        return None
    return int(number)


def _check_dt(value, errors):
    number = to_finite_float(value)
    if number is None:
        errors.append(f"[incorrect time parameter] dt = {value!r} is not a finite number")
        return None
    if number <= 0:
        errors.append(f"[incorrect time parameter] dt = {number:g} must be positive")
        return None
    if number > 1:
        errors.append(f"[incorrect time parameter] dt = {number:g} must not exceed 1 day")
        return None
    if abs(1.0 / number - round(1.0 / number)) > 1e-9:
        errors.append(f"[incorrect time parameter] 1/dt must be an integer (dt = {number:g})")
        return None
    return number


def validate_sir_config(config) -> dict:
    """Validate SIR parameters, collecting all problems into one ValueError.

    Detected anomaly categories: invalid type, negative values, out-of-range
    parameters, division by zero (gamma = 0), abnormal population, abnormal
    initial conditions and incorrect time parameters.
    Returns a normalized configuration dict on success.
    """
    cfg = merge_config(DEFAULT_CONFIG, config)
    errors = []
    values = {}
    for key in PARAMETER_KEYS:
        number = to_finite_float(cfg.get(key))
        if number is None:
            errors.append(f"[invalid type] '{key}' = {cfg.get(key)!r} is not a finite number")
        else:
            values[key] = number

    for key in ("beta", "gamma", "S0", "I0", "R0"):
        if key in values and values[key] < 0:
            errors.append(f"[negative value] '{key}' = {values[key]:g} must be non-negative")

    if "N" in values and values["N"] <= 0:
        errors.append(f"[abnormal population] N = {values['N']:g} must be a positive population size")

    for key in ("beta", "gamma"):
        if key in values and values[key] > MAX_RATE:
            errors.append(f"[out-of-range parameter] '{key}' = {values[key]:g} exceeds the "
                          f"maximum plausible daily rate {MAX_RATE:g}")

    if "gamma" in values and values["gamma"] == 0:
        errors.append("[division by zero] gamma = 0 makes R0 = beta/gamma undefined; "
                      "the recovery rate must be greater than 0")

    if {"N", "S0", "I0", "R0"} <= values.keys() and values["N"] > 0:
        N = values["N"]
        if values["S0"] > N:
            errors.append(f"[abnormal initial condition] S0 = {values['S0']:g} exceeds N = {N:g}")
        total = values["S0"] + values["I0"] + values["R0"]
        if abs(total - N) > 1e-6:
            errors.append(f"[abnormal initial condition] S0 + I0 + R0 = {total:g} must equal N = {N:g}")

    days = _check_days(cfg.get("days"), errors)
    dt = _check_dt(cfg.get("dt"), errors)

    if errors:
        raise ValueError("invalid SIR parameters: " + "; ".join(errors))

    normalized = dict(cfg)
    normalized.update(values)
    normalized["days"] = days
    normalized["dt"] = dt
    return normalized


class SIRModel:
    """SIR model: dS/dt = -beta*S*I/N, dI/dt = beta*S*I/N - gamma*I, dR/dt = gamma*I.

    The config key R0 is the initial recovered count; the basic reproduction
    number beta/gamma is available as ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        cfg = validate_sir_config(config)
        self.config = cfg
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.gamma = cfg["gamma"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.R0_init = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.basic_reproduction_number = self.beta / self.gamma

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        S, I, _ = y
        new_infections = self.beta * S * I / self.N
        recoveries = self.gamma * I
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays S, I, R (one value per day, day 0..days)."""
        validate_sir_config({
            "N": self.N, "beta": self.beta, "gamma": self.gamma, "S0": self.S0,
            "I0": self.I0, "R0": self.R0_init, "days": self.days, "dt": self.dt,
        })
        y0 = np.array([self.S0, self.I0, self.R0_init], dtype=float)
        traj = integrate_rk4(self._rhs, y0, self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0],
            "I": traj[:, 1],
            "R": traj[:, 2],
        }
