"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (contact rate r, transmission rate beta):
    lambda = beta * r * (I + eps * E) / N   (eps only if latent infectiousness is on)
    dS/dt = -lambda * S
    dE/dt =  lambda * S - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

Basic reproduction number:
    without latent infectiousness: R0 = beta * r / gamma
    with latent infectiousness:    R0 = beta * r * (1/gamma + eps/sigma)
"""

import numpy as np

from config import SEIR_PARAMS
from models.numerics import merge_config, rk4_integrate
from models.validation import ParameterValidator

MAX_RATE = 100.0


class SEIRModel:
    """Deterministic SEIR epidemic model with optional latent-period infectiousness."""

    def __init__(self, config=None):
        cfg = merge_config(SEIR_PARAMS, config, s0_others=("E0", "I0", "R0"))
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.sigma = cfg["sigma"]
        self.gamma = cfg["gamma"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.latent_infectiousness = bool(cfg["latent_infectiousness"])
        self.latent_infectivity = float(cfg["latent_infectivity"])
        self.validate()

    def validate(self):
        """Check parameters; raise ValueError on any anomaly."""
        validator = ParameterValidator()
        validator.check_population(self.N)
        if validator.check_non_negative("beta", self.beta):
            validator.check_range("beta", self.beta, 0.0, MAX_RATE)
        if validator.check_non_negative("sigma", self.sigma):
            validator.check_range("sigma", self.sigma, 0.0, MAX_RATE)
        if validator.check_non_negative("gamma", self.gamma):
            validator.check_range("gamma", self.gamma, 0.0, MAX_RATE)
        if validator.check_non_negative("r", self.r):
            validator.check_range("r", self.r, 0.0, 1000.0)
        if validator.check_non_negative("latent_infectivity", self.latent_infectivity):
            validator.check_range("latent_infectivity", self.latent_infectivity, 0.0, 1.0)
        validator.check_initial_conditions(
            self.N, S0=self.S0, E0=self.E0, I0=self.I0, R0=self.R0
        )
        validator.check_time(self.days, self.dt)
        validator.raise_if_invalid()

    def basic_reproduction_number(self):
        """Return the basic reproduction number, guarding against zero denominators."""
        base = float(self.beta) * float(self.r)
        eps = self.latent_infectivity if self.latent_infectiousness else 0.0
        if self.gamma <= 0:
            return float("inf") if base > 0 else 0.0
        if self.latent_infectiousness:
            if self.sigma <= 0:
                return float("inf") if base * eps > 0 else base / self.gamma
            return base * (1.0 / self.gamma + eps / self.sigma)
        return base / self.gamma

    def run_simulation(self):
        """Integrate the SEIR system.

        Returns
        -------
        dict
            "S", "E", "I", "R", "time": numpy arrays (day 0 .. days);
            "R0_basic": float basic reproduction number.
        """
        self.validate()
        N = float(self.N)
        base = float(self.beta) * float(self.r)
        sigma = float(self.sigma)
        gamma = float(self.gamma)
        eps = self.latent_infectivity if self.latent_infectiousness else 0.0

        def deriv(y):
            S, E, I, _ = y
            force = base * (I + eps * E) / N
            new_exposed = force * S
            progressions = sigma * E
            recoveries = gamma * I
            return np.array(
                [-new_exposed, new_exposed - progressions, progressions - recoveries, recoveries]
            )

        traj = rk4_integrate(
            deriv, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt
        )
        days = int(self.days)
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(days + 1, dtype=float),
            "R0_basic": self.basic_reproduction_number(),
        }
