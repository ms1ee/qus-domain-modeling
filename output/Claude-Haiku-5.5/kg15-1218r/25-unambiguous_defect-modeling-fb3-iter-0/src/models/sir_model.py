"""Susceptible-Infectious-Recovered (SIR) model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma (as specified by the PRD).
"""

import numpy as np

from models._numerics import (
    check_number,
    check_positive_int,
    check_time_step,
    integrate_rk4,
    merge_config,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR epidemic model simulated with an RK4 integrator.

    Invalid parameters (negative beta, non-positive gamma, inconsistent initial
    counts, ...) are reported by raising ValueError in the constructor.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_positive_int("N", cfg["N"])
        self.beta = check_number("beta", cfg["beta"], minimum=0.0)
        self.gamma = check_number("gamma", cfg["gamma"])
        if self.gamma <= 0:
            raise ValueError(
                "recovery rate gamma must be positive (gamma=0 makes R0 undefined)"
            )
        self.I0 = check_number("I0", cfg["I0"], minimum=0.0)
        self.initial_recovered = check_number("R0", cfg["R0"], minimum=0.0)
        s0 = cfg["S0"]
        if s0 is None:
            s0 = self.N - self.I0 - self.initial_recovered
        self.S0 = check_number("S0", s0, minimum=0.0)
        if self.S0 + self.I0 + self.initial_recovered > self.N + 1e-9:
            raise ValueError("S0 + I0 + R0 must not exceed N")
        self.days = check_positive_int("days", cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        # Basic reproduction number R0 = beta / gamma.
        self.r0 = self.beta / self.gamma

    def _rhs(self, y):
        """Right-hand side of the SIR system for state y = [S, I, R]."""
        s, i, _ = y
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with keys "S", "I", "R": numpy arrays with one value per
        day from day 0 to day ``days`` (inclusive).
        """
        y0 = [self.S0, self.I0, self.initial_recovered]
        traj = integrate_rk4(self._rhs, y0, self.days, self.dt)
        return {
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
