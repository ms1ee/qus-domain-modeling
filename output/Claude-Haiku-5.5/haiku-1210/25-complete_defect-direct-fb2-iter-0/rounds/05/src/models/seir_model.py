"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model.

Standard SEIR equations (frequency-dependent transmission):

    dS/dt = -beta * S * (I + eps * E) / N
    dE/dt =  beta * S * (I + eps * E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

The system is integrated with the classical fourth-order Runge-Kutta method
using an internal step of at most 0.1 day, so the daily values are accurate
solutions of the ODE system. No clipping is applied, so S + E + I + R = N is
preserved.
"""

import numpy as np

from models._common import (
    check_days,
    check_non_negative,
    check_population,
    check_positive,
    merge_config,
)
from models._integrator import check_time_step

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,  # None -> N - E0 - I0 - R0 (equals N-1 for the PRD defaults)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    # Relative infectiousness of exposed individuals (0 = not infectious,
    # which is the standard SEIR model; 1 = as infectious as infectious people).
    "exposed_infectiousness": 0.0,
}

MAX_INTERNAL_STEP = 0.1  # days


class SEIRModel:
    """SEIR model with optional infectiousness during the latent period.

    The basic reproduction number is R0 = beta * (1 + eps) / gamma, which
    reduces to beta / gamma for eps = 0. If gamma = 0 it is reported as inf.

    Attributes: N (total population), beta, sigma, gamma, S0, E0, I0, R0
    (initial recovered count), exposed_infectiousness, days, dt.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        self.R0_init = self.R0  # backward-compatible alias
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = check_non_negative("S0", cfg["S0"])
        self.epsilon = check_non_negative(
            "exposed_infectiousness", cfg["exposed_infectiousness"]
        )
        self.exposed_infectiousness = self.epsilon
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        check_population(
            self.N, S=self.S0, E=self.E0, I=self.I0, R=self.R0
        )

    def basic_reproduction_number(self):
        """Return R0 = beta * (1 + eps) / gamma (inf when gamma is zero)."""
        if self.gamma == 0:
            return float("inf")
        return float(self.beta * (1.0 + self.epsilon) / self.gamma)

    def _rhs(self, t, y):
        """Right-hand side of the SEIR equations."""
        S, E, I, _ = y
        force = self.beta * S * (I + self.epsilon * E) / self.N
        progression = self.sigma * E
        recoveries = self.gamma * I
        return np.array([-force, force - progression, progression - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation and return daily arrays.

        Returns a dictionary with keys "S", "E", "I", "R" and "time"
        (numpy arrays of length days + 1, day 0 to day days) and
        "R0_basic" (float).
        """
        n_sub = max(1, int(np.ceil(1.0 / MAX_INTERNAL_STEP)))
        h = 1.0 / n_sub
        y = np.array([self.S0, self.E0, self.I0, self.R0], dtype=float)
        history = np.empty((self.days + 1, 4))
        history[0] = y
        t = 0.0
        for day in range(1, self.days + 1):
            for _ in range(n_sub):
                k1 = self._rhs(t, y)
                k2 = self._rhs(t + h / 2.0, y + h / 2.0 * k1)
                k3 = self._rhs(t + h / 2.0, y + h / 2.0 * k2)
                k4 = self._rhs(t + h, y + h * k3)
                y = y + h / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
                t += h
            history[day] = y
        if not np.all(np.isfinite(history)):
            raise ValueError("numerical instability: non-finite SEIR solution")
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": history[:, 0].copy(),
            "E": history[:, 1].copy(),
            "I": history[:, 2].copy(),
            "R": history[:, 3].copy(),
            "R0_basic": self.basic_reproduction_number(),
        }
