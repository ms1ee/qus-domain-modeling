"""Susceptible-Exposed-Infectious-Recovered (SEIR) model with optional latent infectiousness."""

import numpy as np

from models.common import integrate_daily, merge_config, to_float, to_int, validate_time

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,          # None -> N - E0 - I0 - R0
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "infectious_during_latent": False,
    "latent_infectivity": 0.5,
}


class SEIRModel:
    """SEIR model with force of infection beta*r*(I + w*E)/N.

    ``w`` (latent_infectivity) is used only when ``infectious_during_latent`` is True.
    The basic reproduction number is R0 = beta*r*(w/sigma + 1/gamma).
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = to_int("N", cfg["N"], minimum=1)
        self.beta = to_float("beta", cfg["beta"], minimum=0.0)
        self.sigma = to_float("sigma", cfg["sigma"], minimum=0.0)
        self.gamma = to_float("gamma", cfg["gamma"], minimum=0.0)
        self.r = to_float("r", cfg["r"], minimum=0.0)
        if self.sigma == 0:
            raise ValueError("sigma (incubation-to-infection rate) must be > 0")
        if self.gamma == 0:
            raise ValueError("gamma (recovery rate) must be > 0")
        self.E0 = to_int("E0", cfg["E0"], minimum=0)
        self.I0 = to_int("I0", cfg["I0"], minimum=0)
        self.R0_init = to_int("R0", cfg["R0"], minimum=0)
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0_init
        else:
            self.S0 = to_int("S0", cfg["S0"], minimum=0)
        if self.S0 + self.E0 + self.I0 + self.R0_init != self.N:
            raise ValueError(
                f"abnormal initial conditions: S0+E0+I0+R0 = "
                f"{self.S0 + self.E0 + self.I0 + self.R0_init} must equal N = {self.N}")
        self.days, self.dt = validate_time(cfg["days"], cfg["dt"])
        self.infectious_during_latent = bool(cfg["infectious_during_latent"])
        self.latent_infectivity = to_float("latent_infectivity", cfg["latent_infectivity"],
                                           minimum=0.0, maximum=1.0)
        self._latent_weight = self.latent_infectivity if self.infectious_during_latent else 0.0
        self.initial_state = np.array([self.S0, self.E0, self.I0, self.R0_init], dtype=float)
        self.R0_basic = self.beta * self.r * (self._latent_weight / self.sigma + 1.0 / self.gamma)

    def _derivative(self, y):
        """Right-hand side of the SEIR equations for state y = [S, E, I, R]."""
        S, E, I, _ = y
        force = self.beta * self.r * (I + self._latent_weight * E) / self.N
        infection = force * S
        progression = self.sigma * E
        recovery = self.gamma * I
        return np.array([-infection, infection - progression, progression - recovery, recovery])

    def run_simulation(self):
        """Simulate; returns "S", "E", "I", "R", "time" arrays and the float "R0_basic"."""
        traj = integrate_daily(self._derivative, self.initial_state, self.days, self.dt)
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.R0_basic),
        }
