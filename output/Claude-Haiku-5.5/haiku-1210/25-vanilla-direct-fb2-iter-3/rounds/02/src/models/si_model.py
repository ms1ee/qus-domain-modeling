"""Susceptible-Infectious (SI) epidemic model."""
import numpy as np

from models import validation
from models.integrator import rk4_integrate

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """Closed-population SI model.

    dS/dt = -beta*r*S*I/N,  dI/dt = beta*r*S*I/N
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.result = None
        self._validate()
        self.days = int(self.days)

    def _validate(self):
        """Raise ValueError describing every invalid parameter."""
        errors = []
        validation.check_nonnegative(errors, "beta", self.beta)
        validation.check_nonnegative(errors, "r", self.r)
        validation.check_time_parameters(errors, self.days, self.dt)
        validation.check_population(errors, self.N, {"S0": self.S0, "I0": self.I0})
        validation.raise_if_errors(errors)

    def run_simulation(self):
        """Run the simulation and return {"time", "S", "I"} arrays (day 0..days)."""
        N = float(self.N)
        k = float(self.beta) * float(self.r)

        def rhs(y):
            S, I = y
            new_inf = k * S * I / N
            return np.array([-new_inf, new_inf])

        traj = rk4_integrate(rhs, [self.S0, self.I0], self.days, self.dt)
        self.result = {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0],
            "I": traj[:, 1],
        }
        return self.result
