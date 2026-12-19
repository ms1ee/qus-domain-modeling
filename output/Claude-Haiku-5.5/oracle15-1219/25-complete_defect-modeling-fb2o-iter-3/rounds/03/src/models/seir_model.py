"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model.

Equations::

    dS/dt = -c * S * (I + eps * E) / N
    dE/dt =  c * S * (I + eps * E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

where the effective transmission coefficient is ``c = beta * r``: ``beta``
is the per-contact transmission probability and ``r`` the contact rate, the
same convention used by the SI model of the PRD (beta = 0.01, r = 10).
``eps`` (config key ``latent_infectiousness``) is the relative
infectiousness of exposed individuals; 0 means no transmission during the
incubation period. The basic reproduction number is R0 = beta * r / gamma.
The system is integrated with classical RK4 on a grid of step ``dt`` and
sampled at integer days 0..days.
"""

import numpy as np

from models.base import (
    EpidemicModel,
    check_initial_compartments,
    merge_config,
    require_number,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "r": 10.0,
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


class SEIRModel(EpidemicModel):
    """SEIR model with contact rate and optional latent-period infectiousness."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        population = require_number("N", cfg["N"], positive=True)
        days = require_number("days", cfg["days"], positive=True)
        self.beta = require_number("beta", cfg["beta"], nonnegative=True)
        self.r = require_number("r", cfg["r"], nonnegative=True)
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
        self.N = int(self.total_population)
        self.transmission_coefficient = self.beta * self.r
        self.basic_reproduction_number = self.transmission_coefficient / self.gamma
        self.time = np.arange(self.simulation_days + 1, dtype=float)

    def _rhs(self, t, y):
        """Right-hand side of the SEIR equations."""
        s = max(y[0], 0.0)
        e = max(y[1], 0.0)
        i = max(y[2], 0.0)
        infection = (self.transmission_coefficient * s
                     * (i + self.latent_infectiousness * e) / self.N)
        progression = self.sigma * e
        recovery = self.gamma * i
        return np.array([-infection, infection - progression, progression - recovery, recovery])

    def run_simulation(self):
        """Integrate the model.

        Returns
        -------
        dict
            ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"time"``: arrays with one
            value per day (day 0..days), and ``"R0_basic"``: float basic
            reproduction number beta * r / gamma.
        """
        trajectory = rk4_integrate(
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
