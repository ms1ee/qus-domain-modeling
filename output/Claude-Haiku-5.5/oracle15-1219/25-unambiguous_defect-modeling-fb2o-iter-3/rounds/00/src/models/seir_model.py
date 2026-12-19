"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""
from __future__ import annotations

import numpy as np

from models.base_model import (
    EpidemicModel,
    integrate_ode,
    merge_config,
    resolve_susceptible,
    validate_non_negative,
    validate_positive,
)

# Default parameters of the SEIR model (PRD section 2.1).
# epsilon is the relative infectiousness of exposed (latent) individuals;
# 0 reproduces the standard SEIR model (no infectiousness in the latent period).
SEIR_DEFAULTS = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,  # None -> derived as N - E0 - I0 - R0 (= N - 1 by default)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 1.0,
    "epsilon": 0.0,
}


class SEIRModel(EpidemicModel):
    """SEIR model with contact rate r.

    Equations (force of infection lambda = r*beta*(I + epsilon*E)/N):
        dS/dt = -lambda*S
        dE/dt = lambda*S - sigma*E
        dI/dt = sigma*E - gamma*I
        dR/dt = gamma*I
    """

    def __init__(self, config=None) -> None:
        cfg = merge_config(SEIR_DEFAULTS, config)
        super().__init__("SEIR", cfg["days"], cfg["N"], cfg["dt"])
        self.beta = validate_non_negative(cfg["beta"], "beta")
        self.sigma = validate_positive(cfg["sigma"], "sigma")
        self.gamma = validate_positive(cfg["gamma"], "gamma")
        self.r = validate_non_negative(cfg["r"], "r")
        self.epsilon = validate_non_negative(cfg["epsilon"], "epsilon")
        self.E0 = validate_non_negative(cfg["E0"], "E0")
        self.I0 = validate_non_negative(cfg["I0"], "I0")
        self.initial_recovered = validate_non_negative(cfg["R0"], "R0")
        self.S0 = resolve_susceptible(
            cfg["S0"], self.N,
            {"E0": self.E0, "I0": self.I0, "R0": self.initial_recovered})
        # Next-generation estimate: exposed individuals (weight epsilon) last
        # 1/sigma days, infectious ones last 1/gamma days.
        self.basic_reproduction_number = self.r * self.beta * (
            self.epsilon / self.sigma + 1.0 / self.gamma)

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations for state y = [S, E, I, R]."""
        s, e, i, _ = y
        force = self.r * self.beta * s * (i + self.epsilon * e) / self.N
        return np.array([
            -force,
            force - self.sigma * e,
            self.sigma * e - self.gamma * i,
            self.gamma * i,
        ])

    def run_simulation(self) -> dict:
        """Integrate the model and return daily S, E, I, R arrays and R0."""
        traj = integrate_ode(self._derivative,
                             [self.S0, self.E0, self.I0, self.initial_recovered],
                             self.days, self.dt)
        return {
            "time": self.time_axis(),
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "R0_basic": float(self.basic_reproduction_number),
        }
