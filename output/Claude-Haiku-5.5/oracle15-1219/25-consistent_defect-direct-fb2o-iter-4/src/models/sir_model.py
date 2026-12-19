"""SIR (Susceptible-Infectious-Recovered) model with parameter validation.

Equations::

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma.  Because R0 is defined
through a division by gamma, gamma must be strictly positive; a zero or
negative recovery rate is rejected with a clear ValueError instead of
silently degenerating or dividing by zero.
"""

from __future__ import annotations

import numpy as np

from models.integrator import rk4_integrate
from models.validation import (check_initial_conditions, check_population,
                               check_rate, check_time, to_float)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR model.

    Configuration keys: N, beta, gamma, S0, I0, R0 (initial recovered count),
    days, dt.  If ``S0`` is not given it is derived as ``N - I0 - R0``.
    Invalid parameters raise ``ValueError`` with a specific message.
    """

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        self.config = cfg
        self.N = check_population(cfg["N"])
        self.beta = check_rate("beta", cfg["beta"])
        gamma = check_rate("gamma", cfg["gamma"])
        if gamma == 0:
            raise ValueError(
                "invalid parameter: gamma = 0 is not allowed for the SIR model because "
                "R0 = beta / gamma would be undefined (division by zero); use a positive "
                "gamma or the SI model instead"
            )
        self.gamma = gamma
        i0 = to_float("I0", cfg["I0"])
        r0 = to_float("R0", cfg["R0"])
        if "S0" in user:
            s0 = to_float("S0", user["S0"])
        else:
            s0 = self.N - i0 - r0
        init = check_initial_conditions(self.N, {"S0": s0, "I0": i0, "R0": r0})
        self.S0 = init["S0"]
        self.I0 = init["I0"]
        self.R0 = init["R0"]
        self.days, self.dt = check_time(cfg["days"], cfg["dt"])

    def basic_reproduction_number(self) -> float:
        """Return R0 = beta / gamma (gamma is always positive here)."""
        return self.beta / self.gamma

    def run_simulation(self) -> dict:
        """Integrate the model and return daily ``S``, ``I`` and ``R`` arrays."""
        N, beta, gamma = self.N, self.beta, self.gamma

        def deriv(y: np.ndarray) -> np.ndarray:
            s, i, _ = y
            infection = beta * s * i / N
            recovery = gamma * i
            return np.array([-infection, infection - recovery, recovery])

        traj = rk4_integrate(deriv, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy(), "R": traj[:, 2].copy()}
