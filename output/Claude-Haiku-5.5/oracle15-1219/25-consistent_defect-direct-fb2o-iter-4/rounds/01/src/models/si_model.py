"""SI (Susceptible-Infectious) model.

Equations (N = S + I is constant)::

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

from __future__ import annotations

import numpy as np

from models.integrator import rk4_integrate
from models.validation import (check_initial_conditions, check_population,
                               check_rate, check_time, to_float)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """Susceptible-Infectious model with mass-action contact dynamics.

    Configuration keys: N, beta, r, S0, I0, days, dt.  If ``S0`` is not given
    it is derived as ``N - I0``.
    """

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        self.config = cfg
        self.N = check_population(cfg["N"])
        self.beta = check_rate("beta", cfg["beta"])
        self.r = check_rate("r", cfg["r"])
        i0 = to_float("I0", cfg["I0"])
        s0 = to_float("S0", user["S0"]) if "S0" in user else self.N - i0
        init = check_initial_conditions(self.N, {"S0": s0, "I0": i0})
        self.S0 = init["S0"]
        self.I0 = init["I0"]
        self.days, self.dt = check_time(cfg["days"], cfg["dt"])

    def run_simulation(self) -> dict:
        """Integrate the model and return daily ``S`` and ``I`` arrays."""
        N = self.N
        k = self.beta * self.r

        def deriv(y: np.ndarray) -> np.ndarray:
            s, i = y
            flow = k * s * i / N
            return np.array([-flow, flow])

        traj = rk4_integrate(deriv, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
