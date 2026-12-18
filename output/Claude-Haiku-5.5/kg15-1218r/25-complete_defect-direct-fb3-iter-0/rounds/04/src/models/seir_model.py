"""Deterministic SEIR (Susceptible-Exposed-Infectious-Recovered) model."""

import numpy as np

from models.common import (check_population, get_count, get_number,
                           merge_config, resolve_susceptible)
from models.integrators import integrate_daily, steps_per_day

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,   # None -> N - E0 - I0 - R0
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    # Relative infectiousness of exposed (incubating) individuals; 0 = not infectious.
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model.

    dS/dt = -beta*S*(I + eps*E)/N
    dE/dt = beta*S*(I + eps*E)/N - sigma*E
    dI/dt = sigma*E - gamma*I
    dR/dt = gamma*I
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = get_number(cfg, "N", positive=True)
        self.beta = get_number(cfg, "beta")
        self.sigma = get_number(cfg, "sigma", positive=True)
        self.gamma = get_number(cfg, "gamma", positive=True)
        self.latent_infectiousness = get_number(cfg, "latent_infectiousness")
        self.E0 = get_number(cfg, "E0")
        self.I0 = get_number(cfg, "I0")
        # Initial recovered count.
        self.R0 = get_number(cfg, "R0")
        self.S0 = resolve_susceptible(cfg, self.N, ["E0", "I0", "R0"])
        self.days = get_count(cfg, "days", minimum=1)
        self.dt = get_number(cfg, "dt", positive=True)
        steps_per_day(self.dt)
        check_population(self.N, {"S": self.S0, "E": self.E0,
                                  "I": self.I0, "R": self.R0})

    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta / gamma (as defined in the PRD)."""
        return self.beta / self.gamma

    def extended_reproduction_number(self):
        """Reproduction number including infectiousness during the incubation period.

        R = beta * (1/gamma + eps/sigma); equals beta/gamma when eps = 0.
        """
        return self.beta * (1.0 / self.gamma + self.latent_infectiousness / self.sigma)

    def _rhs(self, *args):
        """Right-hand side of the SEIR equations.

        Accepts either ``_rhs(y)`` or the scipy-style ``_rhs(t, y)``; the
        system is autonomous, so the time argument is ignored.
        """
        y = args[-1]
        s, e, i, r = np.asarray(y, dtype=float)
        force = self.beta * s * (i + self.latent_infectiousness * e) / self.N
        progression = self.sigma * e
        recovery = self.gamma * i
        return np.array([-force, force - progression, progression - recovery, recovery])

    def run_simulation(self):
        """Run the simulation and return daily arrays plus R0_basic."""
        traj = integrate_daily(self._rhs, [self.S0, self.E0, self.I0, self.R0],
                               self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "R0_basic": float(self.basic_reproduction_number()),
        }
