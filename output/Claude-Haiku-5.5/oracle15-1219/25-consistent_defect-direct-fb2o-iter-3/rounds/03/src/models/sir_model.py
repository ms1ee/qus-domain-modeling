"""Susceptible-Infectious-Recovered (SIR) model with parameter validation.

Equations: dS/dt = -beta*S*I/N, dI/dt = beta*S*I/N - gamma*I, dR/dt = gamma*I.
The basic reproduction number is R0 = beta/gamma (attribute ``R0``).
The config key ``R0`` is the initial number of recovered individuals and is
stored as ``initial_recovered``.

gamma must be strictly positive: gamma = 0 would make R0 = beta/gamma
undefined (division by zero), so such configurations are rejected with a
clear ValueError message.
"""

import math

import numpy as np

from models.common import (check_initial_conditions, check_number, check_positive,
                           check_time, is_finite_number, raise_if_errors, rk4_integrate)

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
    "days": 100, "dt": 1.0,
}
BETA_MAX = 10.0
GAMMA_MAX = 10.0


def basic_reproduction_number(beta, gamma):
    """Return R0 = beta/gamma, guarding against division by zero.

    beta == 0 gives 0; gamma == 0 gives infinity (only reachable if called
    directly, the model constructor rejects gamma <= 0).
    """
    if beta == 0:
        return 0.0
    if gamma == 0:
        return math.inf
    return beta / gamma


def collect_sir_errors(cfg):
    """Return a list of parameter anomalies found in the SIR configuration.

    Detected anomaly types: non-positive population, negative, zero or
    out-of-range rates (gamma must be > 0 because R0 = beta/gamma), abnormal
    (negative or inconsistent) initial conditions, and incorrect time parameters.
    """
    errors = []
    check_positive(errors, "N", cfg["N"])
    check_number(errors, "beta", cfg["beta"], minimum=0.0, maximum=BETA_MAX)
    if is_finite_number(cfg["gamma"]):
        if cfg["gamma"] == 0:
            errors.append("gamma=0 is invalid: a zero recovery rate makes the basic "
                          "reproduction number R0 = beta/gamma undefined (division by zero); "
                          "gamma must be positive")
        elif cfg["gamma"] < 0:
            errors.append(f"gamma must be positive, got {cfg['gamma']} (negative recovery rate)")
        elif cfg["gamma"] > GAMMA_MAX:
            errors.append(f"gamma={cfg['gamma']} is out of the valid range (0, {GAMMA_MAX}]")
    else:
        errors.append(f"gamma must be a finite number, got {cfg['gamma']!r}")
    check_initial_conditions(errors, cfg["N"],
                             {"S0": cfg["S0"], "I0": cfg["I0"], "R0": cfg["R0"]})
    check_time(errors, cfg["days"], cfg["dt"])
    return errors


class SIRModel:
    """SIR model with validated parameters (gamma must be positive)."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        raise_if_errors(collect_sir_errors(cfg))
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.initial_recovered = float(cfg["R0"])  # config key R0 = initial recovered count
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        # Basic reproduction number R0 = beta/gamma
        self.R0 = basic_reproduction_number(self.beta, self.gamma)
        self.basic_reproduction_number = self.R0

    def _rhs(self, y):
        """Right-hand side of the SIR equations."""
        S, I, R = y
        new_infections = self.beta * S * I / self.N
        recoveries = self.gamma * I
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation; returns daily arrays "S", "I", "R" and "time"."""
        traj = rk4_integrate(self._rhs,
                             [self.S0, self.I0, self.initial_recovered],
                             self.days, self.dt)
        return {
            "S": traj[:, 0],
            "I": traj[:, 1],
            "R": traj[:, 2],
            "time": np.arange(self.days + 1, dtype=float),
        }
