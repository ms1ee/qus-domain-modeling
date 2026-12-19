"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model.

Equations::

    dS/dt = -beta * S * (I + eps * E) / N
    dE/dt =  beta * S * (I + eps * E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``eps`` (config key ``latent_infectiousness``) is the relative
infectiousness of exposed individuals; 0 means no transmission during the
incubation period.

The model is advanced as a discrete time-step simulation (forward Euler),
matching the day-by-day formulation described in the PRD. The step size is
``dt`` days; values are reported at integer days 0..days.
"""

import numpy as np

from models.base import (
    EpidemicModel,
    check_initial_compartments,
    merge_config,
    require_number,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectiousness": 0.0,
}


def euler_integrate(rhs, y0, days, dt):
    """Integrate ``dy/dt = rhs(t, y)`` with forward Euler.

    Returns an array of shape (days + 1, len(y0)) sampled at integer days.
    """
    y0 = np.asarray(y0, dtype=float).ravel()
    days = float(days)
    dt = float(dt)
    if days <= 0:
        raise ValueError("days must be > 0")
    if dt <= 0:
        raise ValueError("dt must be > 0")
    n_days = int(round(days))
    n_steps = max(1, int(round(days / dt)))
    h = days / n_steps
    trajectory = np.empty((n_steps + 1, y0.size))
    trajectory[0] = y0
    y = y0.copy()
    t = 0.0
    for step in range(n_steps):
        y = y + h * np.asarray(rhs(t, y), dtype=float)
        t += h
        trajectory[step + 1] = y
    day_index = np.round(np.arange(n_days + 1) * n_steps / days).astype(int)
    return trajectory[day_index]


class SEIRModel(EpidemicModel):
    """SEIR model with optional infectiousness during the latent period."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        population = require_number("N", cfg["N"], positive=True)
        days = require_number("days", cfg["days"], positive=True)
        self.beta = require_number("beta", cfg["beta"], nonnegative=True)
        self.sigma = require_number("sigma", cfg["sigma"], positive=True)
        self.gamma = require_number("gamma", cfg["gamma"], positive=True)
        self.S0 = require_number("S0", cfg["S0"], nonnegative=True)
        self.E0 = require_number("E0", cfg["E0"], nonnegative=True)
        self.I0 = require_number("I0", cfg["I0"], nonnegative=True)
        self.R0 = require_number("R0", cfg["R0"], nonnegative=True)
        self.latent_infectiousness = require_number(
            "latent_infectiousness", cfg["latent_infectiousness"], nonnegative=True
        )
        if self.latent_infectiousness > 1.0:
            raise ValueError("latent_infectiousness must lie in [0, 1]")
        self.dt = require_number("dt", cfg["dt"], positive=True)
        check_initial_compartments(
            population,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0},
        )
        super().__init__("SEIR", population, days)
        self.N = float(self.total_population)
        self.basic_reproduction_number = self.beta / self.gamma
        self.time = np.arange(self.simulation_days + 1, dtype=float)

    def _rhs(self, t, y):
        """Right-hand side of the SEIR equations."""
        s = max(y[0], 0.0)
        e = max(y[1], 0.0)
        i = max(y[2], 0.0)
        infection = self.beta * s * (i + self.latent_infectiousness * e) / self.N
        progression = self.sigma * e
        recovery = self.gamma * i
        return np.array([-infection, infection - progression, progression - recovery, recovery])

    def run_simulation(self):
        """Simulate the model day by day.

        Returns
        -------
        dict
            ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"time"``: arrays with one
            value per day (day 0..days), and ``"R0_basic"``: float basic
            reproduction number beta / gamma.
        """
        trajectory = euler_integrate(
            self._rhs,
            [self.S0, self.E0, self.I0, self.R0],
            self.simulation_days,
            self.dt,
        )
        self.time = np.arange(trajectory.shape[0], dtype=float)
        return {
            "S": trajectory[:, 0],
            "E": trajectory[:, 1],
            "I": trajectory[:, 2],
            "R": trajectory[:, 3],
            "time": self.time.copy(),
            "R0_basic": float(self.basic_reproduction_number),
        }
