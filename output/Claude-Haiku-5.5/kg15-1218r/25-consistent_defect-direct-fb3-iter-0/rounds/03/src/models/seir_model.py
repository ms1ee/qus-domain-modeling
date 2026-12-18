"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

    dS/dt = -beta * r * S * (I + epsilon * E) / N
    dE/dt =  beta * r * S * (I + epsilon * E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``epsilon`` is the relative infectiousness of exposed (incubating) individuals;
0 means the incubation period is not infectious (the PRD default).
The basic reproduction number is R0 = beta * r / gamma.
"""

import numpy as np

from models._common import (ConfigErrors, check_days, check_number,
                            check_population, integrate_daily, steps_per_day)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "epsilon": 0.0,
}


class SEIRModel:
    """SEIR epidemic model with daily output.

    If no ``S0`` is supplied it is set to N - E0 - I0 - R0 (so S0 = N - 1 by default).
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        errors = ConfigErrors()
        self.N = errors.run(lambda: check_number("N", cfg["N"], minimum=0, strict_min=True))
        self.beta = errors.run(lambda: check_number("beta", cfg["beta"], minimum=0))
        self.sigma = errors.run(lambda: check_number("sigma", cfg["sigma"], minimum=0))
        self.gamma = errors.run(lambda: check_number("gamma", cfg["gamma"], minimum=0))
        self.r = errors.run(lambda: check_number("r", cfg["r"], minimum=0))
        self.epsilon = errors.run(lambda: check_number("epsilon", cfg["epsilon"],
                                                       minimum=0, maximum=1))
        self.E0 = errors.run(lambda: check_number("E0", cfg["E0"], minimum=0))
        self.I0 = errors.run(lambda: check_number("I0", cfg["I0"], minimum=0))
        self.R0 = errors.run(lambda: check_number("R0 (initial recovered)", cfg["R0"], minimum=0))
        s0_value = cfg.get("S0")
        if s0_value is None and None not in (self.N, self.E0, self.I0, self.R0):
            s0_value = self.N - self.E0 - self.I0 - self.R0
        self.S0 = errors.run(lambda: check_number("S0", s0_value, minimum=0))
        self.days = errors.run(lambda: check_days(cfg["days"]))
        self.dt = cfg["dt"]
        self.steps_per_day = errors.run(lambda: steps_per_day(cfg["dt"]))
        if None not in (self.N, self.S0, self.E0, self.I0, self.R0):
            errors.run(lambda: check_population(
                self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0}))
        errors.raise_if_any("Invalid SEIR model configuration")
        self.S = None
        self.E = None
        self.I = None
        self.R = None

    @property
    def basic_reproduction_number(self):
        """R0 = beta * r / gamma (infinite when gamma = 0)."""
        if self.gamma == 0:
            return float("inf") if self.beta * self.r > 0 else 0.0
        return self.beta * self.r / self.gamma

    def _derivative(self, y):
        """Right-hand side of the SEIR equations."""
        S, E, I, _ = y
        force = self.beta * self.r * S * (I + self.epsilon * E) / self.N
        return np.array([
            -force,
            force - self.sigma * E,
            self.sigma * E - self.gamma * I,
            self.gamma * I,
        ])

    def run_simulation(self):
        """Integrate from day 0 to ``days``.

        Returns arrays under 'S', 'E', 'I', 'R' and 'time', plus 'R0_basic' (float).
        """
        traj = integrate_daily(self._derivative, [self.S0, self.E0, self.I0, self.R0],
                               self.days, self.steps_per_day)
        self.S = traj[:, 0].copy()
        self.E = traj[:, 1].copy()
        self.I = traj[:, 2].copy()
        self.R = traj[:, 3].copy()
        return {
            "S": self.S.copy(),
            "E": self.E.copy(),
            "I": self.I.copy(),
            "R": self.R.copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
