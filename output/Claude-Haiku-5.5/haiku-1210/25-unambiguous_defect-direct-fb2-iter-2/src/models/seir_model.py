"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Discrete daily-step (explicit Euler) simulation of

dS/dt = -beta * r * S * (I + epsilon * E) / N
dE/dt =  beta * r * S * (I + epsilon * E) / N - sigma * E
dI/dt =  sigma * E - gamma * I
dR/dt =  gamma * I

epsilon is the relative infectiousness of exposed (incubating) individuals.
epsilon = 0 gives the standard SEIR model. The basic reproduction number is
reported as R0_basic = beta * (epsilon / sigma + 1 / gamma), i.e. beta / gamma
when epsilon = 0, following the PRD's R0 = beta / gamma convention.

Unusual but valid rates (sigma = 0 or gamma = 0) do not crash the model:
they are accepted and the corresponding reproduction-number term is infinite.
Negative rates and non-numeric values raise ValueError.

Each day is divided into round(1/dt) Euler sub-steps of length 1/round(1/dt).
Values are reported once per day. Euler updates of these equations conserve
S+E+I+R exactly, so no clamping or extra integration is applied.
"""

import math

import numpy as np

from .common import (require_days, require_finite, require_nonnegative,
                     require_population_sum, require_positive, require_time_step)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": None,       # None -> N - E0 - I0 - R0 (i.e. N-1 with the defaults)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 120,
    "dt": 1.0,
    "epsilon": 0.0,
}

_INITIAL_KEYS = ("S0", "E0", "I0", "R0")


def _inverse_rate(rate: float) -> float:
    """Return 1/rate, or infinity when the rate is zero."""
    return math.inf if rate == 0 else 1.0 / rate


class SEIRModel:
    """SEIR model with optional infectiousness during the incubation period."""

    def __init__(self, config=None):
        user_cfg = dict(config) if config else {}
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_cfg)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.sigma = require_nonnegative("sigma", cfg["sigma"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.r = require_nonnegative("r", cfg["r"])
        self.epsilon = require_nonnegative("epsilon", cfg["epsilon"])

        initial = {
            "S0": cfg["S0"],
            "E0": cfg["E0"],
            "I0": cfg["I0"],
            "R0": cfg["R0"],
        }
        initial = self._resolve_initial_conditions(user_cfg, initial)
        self.S0 = require_nonnegative("S0", initial["S0"])
        self.E0 = require_nonnegative("E0", initial["E0"])
        self.I0 = require_nonnegative("I0", initial["I0"])
        self.R0 = require_nonnegative("R0", initial["R0"])
        require_population_sum(self.N, {"S0": self.S0, "E0": self.E0,
                                        "I0": self.I0, "R0": self.R0})

        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        self.R0_basic = self._basic_reproduction_number()
        self.S = None
        self.E = None
        self.I = None
        self.R = None

    def _basic_reproduction_number(self) -> float:
        """R0 = beta * (epsilon / sigma + 1 / gamma), infinite for zero rates."""
        if self.beta == 0:
            return 0.0
        latent_term = 0.0 if self.epsilon == 0 else self.epsilon * _inverse_rate(self.sigma)
        return float(self.beta * (latent_term + _inverse_rate(self.gamma)))

    def _resolve_initial_conditions(self, user_cfg: dict, initial: dict) -> dict:
        """Fill in initial compartments that the caller did not supply.

        S0 defaults to N - E0 - I0 - R0. If the supplied values do not add up
        to N and exactly one compartment was omitted by the caller, that
        compartment is set to the remainder so that the population is conserved.
        """
        values = dict(initial)
        if values["S0"] is None:
            values["S0"] = self.N - values["E0"] - values["I0"] - values["R0"]
            return values
        omitted = [key for key in _INITIAL_KEYS if key not in user_cfg]
        total = sum(float(values[key]) for key in _INITIAL_KEYS)
        if abs(total - self.N) > 1e-6 * max(1.0, abs(self.N)) and len(omitted) == 1:
            key = omitted[0]
            remainder = self.N - sum(float(values[k]) for k in _INITIAL_KEYS if k != key)
            require_finite(key, remainder)
            if remainder >= 0:
                values[key] = remainder
        return values

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        force = self.beta * self.r * s * (i + self.epsilon * e) / self.N
        return np.array([-force,
                         force - self.sigma * e,
                         self.sigma * e - self.gamma * i,
                         self.gamma * i])

    def run_simulation(self) -> dict:
        """Run the simulation and return daily S, E, I, R and the basic R0."""
        steps_per_day = max(1, int(round(1.0 / self.dt)))
        h = 1.0 / steps_per_day
        y = np.array([self.S0, self.E0, self.I0, self.R0], dtype=float)
        out = np.empty((self.days + 1, 4))
        out[0] = y
        for day in range(self.days):
            for _ in range(steps_per_day):
                y = y + h * self._derivatives(y)
            out[day + 1] = y
        self.S = out[:, 0].copy()
        self.E = out[:, 1].copy()
        self.I = out[:, 2].copy()
        self.R = out[:, 3].copy()
        return {"S": self.S, "E": self.E, "I": self.I, "R": self.R,
                "time": np.arange(self.days + 1),
                "R0_basic": float(self.R0_basic)}
