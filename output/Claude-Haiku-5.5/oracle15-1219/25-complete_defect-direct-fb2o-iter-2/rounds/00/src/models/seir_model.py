"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (force of infection includes optional infectiousness during incubation):
    lambda = beta * (I + latent_infectiousness * E) / N
    dS/dt = -lambda * S
    dE/dt =  lambda * S - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta / gamma.
"""

import numpy as np

from numerics import normalize_time_settings, require_number, rk4_integrate

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """Deterministic SEIR model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: optional dict. If None the PRD parameters are used
                (N=10000, S0=N-1, E0=0, I0=1, R0=0). Optional extra key
                ``latent_infectiousness`` (0..1) lets exposed individuals transmit
                with that relative weight; 0 means no transmission in the latent period.

        Raises:
            ValueError: if a parameter is invalid or the initial counts do not sum to N.
        """
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.N = require_number("N", cfg["N"], minimum=0, strict=True)
        self.beta = require_number("beta", cfg["beta"], minimum=0)
        self.sigma = require_number("sigma", cfg["sigma"], minimum=0, strict=True)
        self.gamma = require_number("gamma", cfg["gamma"], minimum=0, strict=True)
        self.E0 = require_number("E0", cfg["E0"], minimum=0)
        self.I0 = require_number("I0", cfg["I0"], minimum=0)
        self.R0 = require_number("R0", cfg["R0"], minimum=0)
        if cfg.get("S0") is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = require_number("S0", cfg["S0"], minimum=0)
        self.latent_infectiousness = require_number(
            "latent_infectiousness", cfg["latent_infectiousness"], minimum=0)
        if self.latent_infectiousness > 1.0:
            raise ValueError("latent_infectiousness must lie in [0, 1]")
        self.days, self.steps_per_day = normalize_time_settings(cfg["days"], cfg["dt"])
        self.dt = float(cfg["dt"])
        if abs(self.S0 + self.E0 + self.I0 + self.R0 - self.N) > 1e-6 * self.N:
            raise ValueError("S0 + E0 + I0 + R0 must equal N for the SEIR model")
        self.R0_basic = self.beta / self.gamma

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict: "time", "S", "E", "I", "R" numpy arrays (one value per day) and
            "R0_basic" (float, beta / gamma).
        """
        def derivative(y):
            s, e, i, _r = y
            force = self.beta * (i + self.latent_infectiousness * e) * s / self.N
            progression = self.sigma * e
            recovery = self.gamma * i
            return np.array([-force, force - progression, progression - recovery, recovery])

        trajectory = rk4_integrate(derivative,
                                   [self.S0, self.E0, self.I0, self.R0],
                                   self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": trajectory[:, 0],
            "E": trajectory[:, 1],
            "I": trajectory[:, 2],
            "R": trajectory[:, 3],
            "R0_basic": float(self.R0_basic),
        }
