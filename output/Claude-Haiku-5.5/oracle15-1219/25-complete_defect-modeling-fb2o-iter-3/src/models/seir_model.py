"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model.

Equations::

    dS/dt = -beta * S * (I + eps * E) / N
    dE/dt =  beta * S * (I + eps * E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``eps`` (config key ``latent_infectiousness``) is the relative
infectiousness of exposed individuals; 0 means no transmission during the
incubation period. The basic reproduction number is R0 = beta / gamma.
The system is integrated with classical RK4 on a grid of step ``dt`` and
sampled at integer days 0..days.

Configuration keys accept the snake/short names used by the PRD
(``N``, ``beta``, ``sigma``, ``gamma``, ``S0``, ``E0``, ``I0``, ``R0``,
``days``, ``dt``) as well as the domain-model names (``transmissionRate``,
``incubationRate``, ``recoveryRate``, ``totalPopulation``,
``simulationDays``).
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
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,  # None -> N - E0 - I0 - R0 (equals N - 1 with the defaults)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectiousness": 0.0,
}

# Alternative (domain-model) names mapped onto the canonical keys.
CONFIG_ALIASES = {
    "transmissionRate": "beta",
    "incubationRate": "sigma",
    "recoveryRate": "gamma",
    "totalPopulation": "N",
    "simulationDays": "days",
}


def _normalise_config(config):
    """Translate alias keys to canonical keys; canonical keys win on conflict."""
    if config is None:
        return None
    if not isinstance(config, dict):
        raise ValueError("config must be a dict or None")
    normalised = {}
    for key, value in config.items():
        canonical = CONFIG_ALIASES.get(key, key)
        if canonical == key or canonical not in config:
            normalised[canonical] = value
    return normalised


class SEIRModel(EpidemicModel):
    """SEIR model with optional infectiousness during the latent period."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, _normalise_config(config))
        population = require_number("N", cfg["N"], positive=True)
        days = require_number("days", cfg["days"], positive=True)
        self.beta = require_number("beta", cfg["beta"], nonnegative=True)
        self.sigma = require_number("sigma", cfg["sigma"], positive=True)
        self.gamma = require_number("gamma", cfg["gamma"], positive=True)
        self.E0 = require_number("E0", cfg["E0"], nonnegative=True)
        self.I0 = require_number("I0", cfg["I0"], nonnegative=True)
        self.R0 = require_number("R0", cfg["R0"], nonnegative=True)
        if cfg["S0"] is None:
            self.S0 = population - self.E0 - self.I0 - self.R0
        else:
            self.S0 = require_number("S0", cfg["S0"], nonnegative=True)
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
        self.basic_reproduction_number = self.beta / self.gamma
        # Domain-model style aliases for the same quantities.
        self.transmission_rate = self.beta
        self.incubation_rate = self.sigma
        self.recovery_rate = self.gamma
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
        """Integrate the model.

        Returns
        -------
        dict
            ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"time"``: arrays with one
            value per day (day 0..days), and ``"R0_basic"``: float basic
            reproduction number beta / gamma.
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
