"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

    dS/dt = -beta * r * S * (I + k * E) / N
    dE/dt =  beta * r * S * (I + k * E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

beta is the transmission rate, r a contact-rate multiplier (default 1, so the
default model is the standard SEIR form with transmission beta*S*I/N), sigma
the incubation-to-infection rate, gamma the recovery rate and k the relative
infectiousness of exposed (incubating) individuals. k = 0 gives the standard
SEIR model; k > 0 is used for the latent-period comparison.

If ``S0`` is not given, the initial susceptible count is derived as
N - E0 - I0 - R0 (for the default configuration this is N - 1 = 9999).

Basic reproduction number:
    R0 = beta * r * (1 / gamma + k / sigma)
which reduces to beta * r / gamma when k = 0 (beta / gamma with r = 1).
"""

import numpy as np

from models.base import merge_config, rk4_integrate
from validation import (
    require_fraction,
    require_non_negative,
    require_population_split,
    require_positive,
    require_positive_int,
    require_time_step,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 1.0,
    "S0": None,  # None -> derived as N - E0 - I0 - R0 (9999 by default)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "exposed_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR epidemic model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.name = "SEIR"
        self.N = require_positive_int("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.incubation_to_infection_rate = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.contact_rate = require_non_negative("r", cfg["r"])
        self.exposed_infectiousness = require_fraction(
            "exposed_infectiousness", cfg["exposed_infectiousness"]
        )
        self.initial_exposed = require_non_negative("E0", cfg["E0"])
        self.initial_infectious = require_non_negative("I0", cfg["I0"])
        self.initial_recovered = require_non_negative("R0", cfg["R0"])
        if cfg.get("S0") is None:
            susceptible = self.N - self.initial_exposed - self.initial_infectious \
                - self.initial_recovered
        else:
            susceptible = cfg["S0"]
        self.initial_susceptible = require_non_negative("S0", susceptible)
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_time_step("dt", cfg["dt"])
        require_population_split(
            self.N,
            {
                "S0": self.initial_susceptible,
                "E0": self.initial_exposed,
                "I0": self.initial_infectious,
                "R0": self.initial_recovered,
            },
        )
        self.basic_reproduction_number = self.beta * self.contact_rate * (
            1.0 / self.gamma + self.exposed_infectiousness / self.incubation_to_infection_rate
        )

    def _derivative(self, y, t=None):
        """Right-hand side of the SEIR equations for state ``y = [S, E, I, R]``.

        The autonomous system does not depend on time. An optional time
        argument is accepted in either position, ``(y, t)`` or ``(t, y)``.
        """
        if np.ndim(y) == 0 and t is not None:
            y, t = t, y
        s, e, i, _ = np.asarray(y, dtype=float)
        force = (self.beta * self.contact_rate * s
                 * (i + self.exposed_infectiousness * e) / self.N)
        progression = self.incubation_to_infection_rate * e
        recovery = self.gamma * i
        return np.array([-force, force - progression, progression - recovery, recovery])

    def run_simulation(self):
        """Simulate the model.

        Returns a dict with numpy arrays "time", "S", "E", "I", "R" and the
        float "R0_basic".
        """
        y0 = [self.initial_susceptible, self.initial_exposed,
              self.initial_infectious, self.initial_recovered]
        trajectory = rk4_integrate(self._derivative, y0, self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "R0_basic": float(self.basic_reproduction_number),
        }
