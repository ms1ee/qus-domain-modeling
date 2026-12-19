"""Deterministic SIR (Susceptible-Infectious-Recovered) epidemic model."""

import logging

import numpy as np

from ._common import (
    build_config,
    integrate_daily,
    require_integer,
    require_number,
    require_split,
    safe_inverse,
    steps_per_day,
)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


def sir_rhs(population, beta, gamma):
    """Return dy/dt for the SIR system with state y = [S, I, R]."""

    def rhs(y):
        s, i, _ = y
        new_infections = beta * s * i / population
        recoveries = gamma * i
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    return rhs


def sir_basic_reproduction_number(beta, gamma):
    """R0 = beta / gamma; infinite when there is no recovery."""
    if beta == 0:
        return 0.0
    return beta * safe_inverse(gamma)


class SIRModel:
    """SIR model with mass-action transmission and linear recovery.

    The config key ``R0`` is the initial number of recovered individuals;
    the basic reproduction number is available as ``basic_reproduction_number``.
    A zero recovery rate is accepted (R0 becomes infinite and a warning is
    logged); negative rates raise ValueError.
    """

    def __init__(self, config=None):
        cfg = build_config(DEFAULT_CONFIG, config)
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.gamma = cfg["gamma"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.basic_reproduction_number = 0.0
        self._validate()

    def _validate(self):
        """Check parameter validity and compute the basic reproduction number."""
        self.N = require_number("N", self.N, 0, strict=True)
        self.beta = require_number("beta", self.beta)
        if self.beta < 0:
            raise ValueError(f"transmission rate beta must be non-negative, got {self.beta}")
        self.gamma = require_number("gamma", self.gamma)
        if self.gamma < 0:
            raise ValueError(f"recovery rate gamma must be non-negative, got {self.gamma}")
        self.S0 = require_number("S0", self.S0, 0)
        self.I0 = require_number("I0", self.I0, 0)
        self.R0 = require_number("R0", self.R0, 0)
        self.days = require_integer("days", self.days, 1)
        steps_per_day(self.dt)
        self.dt = require_number("dt", self.dt, 0, strict=True)
        require_split(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        self.basic_reproduction_number = sir_basic_reproduction_number(self.beta, self.gamma)
        if self.gamma == 0:
            logger.warning("recovery rate is zero: basic reproduction number is infinite "
                           "and no individual recovers")

    def run_simulation(self):
        """Integrate the model; returns arrays "S", "I", "R" and "time"."""
        self._validate()
        rhs = sir_rhs(self.N, self.beta, self.gamma)
        traj = integrate_daily(rhs, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
            "basic_reproduction_number": self.basic_reproduction_number,
        }
