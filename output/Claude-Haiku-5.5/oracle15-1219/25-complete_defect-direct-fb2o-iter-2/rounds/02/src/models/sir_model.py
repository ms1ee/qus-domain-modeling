"""Susceptible-Infectious-Recovered (SIR) model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta / gamma.
"""

import numpy as np

from numerics import (normalize_time_settings, peak_value_and_day,
                      require_number, rk4_integrate)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """Deterministic SIR model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: optional dict with keys N, beta, gamma, S0, I0, R0, days, dt.
                R0 here is the initial number of recovered individuals (not the
                basic reproduction number).

        Raises:
            ValueError: if a parameter is invalid or S0 + I0 + R0 != N.
        """
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.N = require_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = require_number("beta", cfg["beta"], minimum=0)
        self.gamma = require_number("gamma", cfg["gamma"], minimum=0, strict=True)
        self.S0 = require_number("S0", cfg["S0"], minimum=0)
        self.I0 = require_number("I0", cfg["I0"], minimum=0)
        self.R0 = require_number("R0", cfg["R0"], minimum=0)
        self.days, self.steps_per_day = normalize_time_settings(cfg["days"], cfg["dt"])
        self.dt = float(cfg["dt"])
        if abs(self.S0 + self.I0 + self.R0 - self.N) > 1e-6 * self.N:
            raise ValueError("S0 + I0 + R0 must equal N for the SIR model")
        self.basic_reproduction_number = self.beta / self.gamma

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict: "time", "S", "I", "R" numpy arrays (one value per day from day 0 to
            ``days``) and "R0_basic" (float, beta / gamma).
        """
        def derivative(y):
            s, i, _r = y
            new_infections = self.beta * s * i / self.N
            recoveries = self.gamma * i
            return np.array([-new_infections, new_infections - recoveries, recoveries])

        trajectory = rk4_integrate(derivative, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": trajectory[:, 0],
            "I": trajectory[:, 1],
            "R": trajectory[:, 2],
            "R0_basic": float(self.basic_reproduction_number),
        }

    def peak_summary(self, result=None):
        """Return (peak infectious count, peak day) for a simulation result."""
        if result is None:
            result = self.run_simulation()
        return peak_value_and_day(result["I"])
