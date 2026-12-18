"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

    dS/dt = -beta * S * (I + k * E) / N
    dE/dt =  beta * S * (I + k * E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

Integrated with the explicit Euler scheme on a time grid of step ``dt``
(days); results are reported once per day.

``k`` (config key ``latent_infectiousness``) is the relative infectiousness
of exposed individuals during the incubation period; ``k = 0`` reproduces the
standard model in which exposed individuals are not infectious.
"""

import time

import numpy as np

from .numerics import (check_closed_population, check_nonnegative,
                       check_positive, check_time_settings)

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
    """SEIR epidemic model integrated with the explicit Euler method."""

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

    def _rhs(self, *args):
        """Right-hand side of the SEIR equations.

        Accepts ``_rhs(y)`` or ``_rhs(t, y)``; the state vector is always the
        last argument, and time is ignored because the system is autonomous.
        """
        y = args[-1]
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
            ``"S"``, ``"E"``, ``"I"``, ``"R"`` and ``"time"`` arrays (one value
            per day), plus ``"R0_basic"`` (beta / gamma).
        """
        start = time.perf_counter()
        steps_per_day = max(1, int(round(1.0 / self.dt)))
        h = 1.0 / steps_per_day
        state = np.array([self.S0, self.E0, self.I0, self.R0], dtype=float)
        out = np.empty((self.days + 1, 4), dtype=float)
        out[0] = state
        for day in range(self.days):
            for _ in range(steps_per_day):
                state = state + h * self._rhs(state)
            out[day + 1] = state
        out = np.clip(out, 0.0, None)
        self.last_run_seconds = time.perf_counter() - start
        return {
            "time": np.arange(self.days + 1),
            "S": out[:, 0],
            "E": out[:, 1],
            "I": out[:, 2],
            "R": out[:, 3],
            "R0_basic": float(self.basic_reproduction_number),
        }
