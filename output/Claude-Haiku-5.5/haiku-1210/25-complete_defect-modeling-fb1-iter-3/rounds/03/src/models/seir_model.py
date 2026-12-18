"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (per day):
    dS/dt = -beta * S * (I + c * E) / N
    dE/dt =  beta * S * (I + c * E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
c is the relative infectiousness of exposed (latent) individuals; c = 0
gives the standard SEIR model where only infectious individuals transmit.
"""

import numpy as np

from models.base import (integrate_rk4, steps_per_day, validate_days,
                         validate_non_negative, validate_population,
                         validate_positive)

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
    "latent_infectivity": 0.0,
}


class SEIRModel:
    """SEIR model integrated with a fourth-order Runge-Kutta scheme."""

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)
        self.N = validate_positive("N", cfg["N"])
        self.E0 = validate_non_negative("E0", cfg["E0"])
        self.I0 = validate_non_negative("I0", cfg["I0"])
        self.R0 = validate_non_negative("R0", cfg["R0"])
        if "S0" not in user:
            # Susceptibles are whatever remains of the population.
            cfg["S0"] = self.N - self.E0 - self.I0 - self.R0
        self.beta = validate_non_negative("beta", cfg["beta"])
        self.sigma = validate_positive("sigma", cfg["sigma"])
        self.gamma = validate_positive("gamma", cfg["gamma"])
        self.S0 = validate_non_negative("S0", cfg["S0"])
        self.latent_infectivity = validate_non_negative(
            "latent_infectivity", cfg["latent_infectivity"])
        self.days = validate_days(cfg["days"])
        self.dt = float(cfg["dt"])
        steps_per_day(self.dt)  # validates dt
        validate_population(self.N, {"S0": self.S0, "E0": self.E0,
                                     "I0": self.I0, "R0": self.R0})

    def basic_reproduction_number(self):
        """Return the basic reproduction number beta / gamma."""
        return self.beta / self.gamma

    def _derivatives(self, y):
        """Right-hand side of the SEIR equations for state y = [S, E, I, R]."""
        s_val, e_val, i_val, _ = y
        force = self.beta * s_val * (i_val + self.latent_infectivity * e_val) / self.N
        onset = self.sigma * e_val
        recovery = self.gamma * i_val
        return np.array([-force, force - onset, onset - recovery, recovery], dtype=float)

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with numpy arrays "S", "E", "I", "R" and "time"
        (day index), plus "R0_basic" (float, beta / gamma).
        """
        states = integrate_rk4(self._derivatives,
                               [self.S0, self.E0, self.I0, self.R0],
                               self.days, self.dt)
        return {
            "S": states[:, 0].copy(),
            "E": states[:, 1].copy(),
            "I": states[:, 2].copy(),
            "R": states[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.beta / self.gamma),
        }
