"""SIR (Susceptible-Infectious-Recovered) model with parameter validation."""

from __future__ import annotations

import logging

import numpy as np

from models._integrators import euler_daily
from models._validation import (
    check_initial_conditions,
    check_number,
    check_time_parameters,
    is_real_number,
    raise_if_errors,
)

logger = logging.getLogger(__name__)

# Upper bound used to flag out-of-range rates (per day).
MAX_RATE = 1.0

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,       # defaults to N - I0 - R0
    "I0": 1,
    "R0": 0,          # initial recovered count (not the reproduction number)
    "days": 100,
    "dt": 1.0,
}


def _resolve_config(config) -> dict:
    cfg = dict(DEFAULT_CONFIG)
    if config:
        cfg.update(config)
    if cfg.get("S0") is None and all(
        is_real_number(cfg[k]) for k in ("N", "I0", "R0")
    ):
        cfg["S0"] = cfg["N"] - cfg["I0"] - cfg["R0"]
    return cfg


def validate_sir_config(cfg: dict) -> list:
    """Detect parameter anomalies and return a list of specific error messages.

    Checked anomaly types:
      1. abnormal population (N not finite or not positive)
      2. negative values (beta, gamma, initial counts)
      3. out-of-range parameters (beta or gamma above MAX_RATE per day)
      4. abnormal initial conditions (I0 > N, S0+I0+R0 != N)
      5. incorrect time parameters (days not a positive integer, dt not in (0, 1])
      6. invalid (non-numeric) values
    gamma = 0 is accepted by validation (the model reduces to SI); the
    reproduction number R0 = beta/gamma is undefined in that case and is
    reported with a clear error by basic_reproduction_number().
    """
    errors: list = []
    n_ok = check_number("Population N", cfg["N"], errors, positive=True)
    b_ok = check_number("transmission rate beta", cfg["beta"], errors, nonnegative=True)
    if b_ok and cfg["beta"] > MAX_RATE:
        errors.append(f"out-of-range parameter: beta={cfg['beta']} is out of range "
                      f"(must be <= {MAX_RATE} per day)")
    g_ok = check_number("recovery rate gamma", cfg["gamma"], errors, nonnegative=True)
    if g_ok and cfg["gamma"] > MAX_RATE:
        errors.append(f"out-of-range parameter: gamma={cfg['gamma']} is out of range "
                      f"(must be <= {MAX_RATE} per day)")
    s_ok = check_number("initial S0", cfg["S0"], errors, nonnegative=True)
    i_ok = check_number("initial I0", cfg["I0"], errors, nonnegative=True)
    r_ok = check_number("initial R0", cfg["R0"], errors, nonnegative=True)
    if n_ok and s_ok and i_ok and r_ok:
        check_initial_conditions(
            {"S0": cfg["S0"], "I0": cfg["I0"], "R0": cfg["R0"]}, cfg["N"], errors
        )
    check_time_parameters(cfg["days"], cfg["dt"], errors)
    return errors


class SIRModel:
    """SIR model:

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
    """

    def __init__(self, config=None):
        cfg = _resolve_config(config)
        raise_if_errors(validate_sir_config(cfg), "SIR")
        self.config = cfg
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])          # initial recovered count
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        if self.gamma == 0:
            logger.info("gamma=0: recovery disabled, SIR reduces to the SI model")

    def _current_config(self) -> dict:
        return {
            "N": self.N, "beta": self.beta, "gamma": self.gamma,
            "S0": self.S0, "I0": self.I0, "R0": self.R0,
            "days": self.days, "dt": self.dt,
        }

    def basic_reproduction_number(self) -> float:
        """Basic reproduction number R0 = beta / gamma.

        Raises ValueError with a clear message when gamma = 0, because the
        ratio is a division by zero and R0 is undefined in that case.
        """
        if self.gamma == 0:
            raise ValueError(
                "division by zero: gamma=0 makes the basic reproduction number "
                "R0 = beta/gamma undefined (recovery disabled, SI behaviour)"
            )
        return self.beta / self.gamma

    def _safe_r0(self) -> float:
        """R0 for reporting: infinity when gamma = 0 instead of an exception."""
        if self.gamma == 0:
            return float("inf") if self.beta > 0 else 0.0
        return self.beta / self.gamma

    def run_simulation(self) -> dict:
        """Integrate the model; returns daily S, I, R arrays plus time."""
        raise_if_errors(validate_sir_config(self._current_config()), "SIR")
        beta, gamma, n_pop = self.beta, self.gamma, self.N

        def deriv(y):
            s, i, _ = y
            new_inf = beta * s * i / n_pop
            return np.array([-new_inf, new_inf - gamma * i, gamma * i])

        out = euler_daily(deriv, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {
            "S": out[:, 0].copy(),
            "I": out[:, 1].copy(),
            "R": out[:, 2].copy(),
            "time": np.arange(self.days + 1),
            "R0_basic": self._safe_r0(),
        }
