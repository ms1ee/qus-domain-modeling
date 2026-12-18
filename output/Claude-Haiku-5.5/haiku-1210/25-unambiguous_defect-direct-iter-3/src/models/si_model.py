"""SI (Susceptible-Infectious) epidemic model.

Equations: dS/dt = -k S I / N, dI/dt = k S I / N with k = beta * r.
"""

import numpy as np

from models.numerics import (
    check_number,
    check_population,
    check_time_settings,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """Deterministic SI model integrated with RK4."""

    def __init__(self, config=None):
        """Create the model, validating every parameter.

        Raises:
            ValueError: If any parameter is invalid.
        """
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = check_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = check_number("beta", cfg["beta"], minimum=0)
        self.r = check_number("r", cfg["r"], minimum=0)
        self.S0 = check_number("S0", cfg["S0"], minimum=0)
        self.I0 = check_number("I0", cfg["I0"], minimum=0)
        check_population(self.N, self.S0, self.I0)
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])
        self.S = None
        self.I = None

    @property
    def contact_coefficient(self):
        """Effective transmission coefficient k = beta * r."""
        return self.beta * self.r

    def _deriv(self, t, y):
        """Right-hand side of the SI system."""
        S, I = y
        flow = self.contact_coefficient * S * I / self.N
        return np.array([-flow, flow])

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with keys "S" and "I" (arrays, one value per day, day 0..days).
        """
        traj = rk4_integrate(self._deriv, [self.S0, self.I0], self.days, self.dt)
        self.S = traj[:, 0]
        self.I = traj[:, 1]
        return {"S": self.S, "I": self.I}
