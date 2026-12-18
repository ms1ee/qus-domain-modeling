"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

    dS/dt = -beta * S * (I + k * E) / N
    dE/dt =  beta * S * (I + k * E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``k`` (config key ``latent_infectiousness``) is the relative infectiousness
of exposed individuals during the incubation period; ``k = 0`` reproduces the
standard model in which exposed individuals are not infectious.
"""

import time

import numpy as np

from .numerics import (check_closed_population, check_nonnegative,
                       check_positive, check_time_settings, rk4_integrate)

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


class SEIRModel:
    """SEIR epidemic model integrated with RK4."""

    def __init__(self, config=None):
        user_config = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user_config}
        if "S0" not in user_config:
            cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
        self.N = int(check_positive("N", cfg["N"]))
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.S0 = check_nonnegative("S0", cfg["S0"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        self.latent_infectiousness = check_nonnegative(
            "latent_infectiousness", cfg["latent_infectiousness"])
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        check_closed_population(self.N, [self.S0, self.E0, self.I0, self.R0])
        self.last_run_seconds = 0.0

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number beta / gamma."""
        return self.beta / self.gamma

    def _rhs(self, y):
        """Right-hand side of the SEIR equations."""
        susceptible, exposed, infectious, _recovered = y
        force = self.beta * susceptible * (
            infectious + self.latent_infectiousness * exposed) / self.N
        return np.array([
            -force,
            force - self.sigma * exposed,
            self.sigma * exposed - self.gamma * infectious,
            self.gamma * infectious,
        ])

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            ``"S"``, ``"E"``, ``"I"``, ``"R"`` and ``"time"`` arrays, plus
            ``"R0_basic"`` (beta / gamma).
        """
        start = time.perf_counter()
        traj = rk4_integrate(self._rhs, [self.S0, self.E0, self.I0, self.R0],
                             self.days, self.dt)
        traj = np.clip(traj, 0.0, None)
        self.last_run_seconds = time.perf_counter() - start
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "R0_basic": float(self.basic_reproduction_number),
        }
