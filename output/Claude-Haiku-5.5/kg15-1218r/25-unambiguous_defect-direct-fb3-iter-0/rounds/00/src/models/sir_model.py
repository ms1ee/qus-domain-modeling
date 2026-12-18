"""Susceptible-Infectious-Recovered (SIR) model.

dS/dt = -beta * S * I / N
dI/dt =  beta * S * I / N - gamma * I
dR/dt =  gamma * I
"""

import numpy as np

from .common import check_days, check_number, check_population, rk4_integrate

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,      # None -> N - I0 - R0
    "I0": 1,
    "R0": 0,         # initial recovered count
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """Deterministic SIR model integrated with fixed-step RK4.

    Parameter errors raise ValueError in the constructor, so callers can
    report them without the program crashing.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = check_number("N", cfg["N"], allow_zero=False)
        self.beta = check_number("beta", cfg["beta"])  # rejects negative values
        gamma = check_number("gamma", cfg["gamma"])
        if gamma == 0.0:
            raise ValueError(
                "recovery rate gamma must be positive; a zero recovery rate gives "
                "an infinite basic reproduction number R0 = beta/gamma"
            )
        self.gamma = gamma
        self.I0 = check_number("I0", cfg["I0"])
        self.R_initial = check_number("R0", cfg["R0"])
        if cfg.get("S0") is None:
            self.S0 = self.N - self.I0 - self.R_initial
        else:
            self.S0 = check_number("S0", cfg["S0"])
        self.days = check_days(cfg["days"])
        self.dt = check_number("dt", cfg["dt"], allow_zero=False)
        check_population(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R_initial})
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivatives(self, y):
        """Right-hand side of the SIR system for state y = [S, I, R]."""
        susceptible, infected, _ = y
        new_infections = self.beta * susceptible * infected / self.N
        recoveries = self.gamma * infected
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Return a dict with 'time', 'S', 'I' and 'R' arrays (one value per day)."""
        trajectory = rk4_integrate(
            self._derivatives,
            [self.S0, self.I0, self.R_initial],
            self.days,
            self.dt,
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
