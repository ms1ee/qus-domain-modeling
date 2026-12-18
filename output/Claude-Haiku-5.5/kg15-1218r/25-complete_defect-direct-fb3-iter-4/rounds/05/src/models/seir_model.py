"""Standard SEIR model (Susceptible-Exposed-Infectious-Recovered) with optional latent infectiousness."""

import numpy as np

from .utils import (
    check_total,
    merge_config,
    require_days,
    require_non_negative,
    require_positive,
    require_time_step,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,   # None -> N - E0 - I0 - R0 (= N - 1 with the PRD defaults)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    # Relative infectiousness of exposed (latent) individuals; 0 = not infectious.
    "latent_infectivity": 0.0,
}


class SEIRModel:
    """SEIR model with optional infectiousness during the latent period.

    Force of infection: beta * S * (I + c*E) / N, where c = latent_infectivity.
    Basic reproduction number: beta * (c/sigma + 1/gamma).
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.latent_infectivity = require_non_negative(
            "latent_infectivity", cfg["latent_infectivity"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        s0 = cfg["S0"]
        if s0 is None:
            s0 = self.N - self.E0 - self.I0 - self.R0
        self.S0 = require_non_negative("S0", s0)
        check_total(self.S0 + self.E0 + self.I0 + self.R0, self.N, "S0+E0+I0+R0")
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        self.time = np.arange(self.days + 1, dtype=float)
        c = self.latent_infectivity
        self.R0_basic = float(self.beta * (c / self.sigma + 1.0 / self.gamma))

    def _derivative(self, *args):
        """Right-hand side of the SEIR equations.

        Accepts either ``(y)`` or ``(t, y)``; the state is always the last argument.
        """
        y = args[-1]
        s, e, i, _ = y
        force = self.beta * s * (i + self.latent_infectivity * e) / self.N
        progression = self.sigma * e
        recoveries = self.gamma * i
        return np.array([-force, force - progression, progression - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with keys "S", "E", "I", "R" (arrays, one value per day),
            "time" (day numbers) and "R0_basic" (float).
        """
        traj = rk4_integrate(self._derivative,
                             [self.S0, self.E0, self.I0, self.R0],
                             self.days, self.dt)
        self.solution = traj
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": self.time.copy(),
            "R0_basic": self.R0_basic,
        }
