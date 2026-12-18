"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model.

The model is advanced with the explicit forward Euler scheme. With the default
time step of one day, each simulated day is one Euler update:

    new_exposed    = beta * S * (I + eps * E) / N
    new_infectious = sigma * E
    new_recovered  = gamma * I
    S <- S - new_exposed
    E <- E + new_exposed - new_infectious
    I <- I + new_infectious - new_recovered
    R <- R + new_recovered
"""

import numpy as np

from models._common import (
    check_days,
    check_non_negative,
    check_population,
    check_positive,
    merge_config,
)
from models._integrator import check_time_step, steps_per_day

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,  # None -> N - E0 - I0 - R0 (equals N-1 for the PRD defaults)
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    # Relative infectiousness of exposed individuals (0 = not infectious,
    # which is the standard SEIR model; 1 = as infectious as infectious people).
    "exposed_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model with optional infectiousness during the latent period.

    Force of infection: beta * S * (I + eps * E) / N, where eps is
    exposed_infectiousness. The basic reproduction number is
    R0 = beta * (1 + eps) / gamma, which reduces to beta / gamma for eps = 0.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0_init = check_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0_init
        else:
            self.S0 = check_non_negative("S0", cfg["S0"])
        self.epsilon = check_non_negative(
            "exposed_infectiousness", cfg["exposed_infectiousness"]
        )
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        check_population(
            self.N, S=self.S0, E=self.E0, I=self.I0, R=self.R0_init
        )

    def _derivatives(self, state):
        """Return the time derivatives (dS, dE, dI, dR) for the state vector."""
        S, E, I, _ = state
        force = self.beta * S * (I + self.epsilon * E) / self.N
        progression = self.sigma * E
        recoveries = self.gamma * I
        return np.array([-force, force - progression, progression - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation with forward Euler and return daily arrays.

        Returns a dictionary with keys "S", "E", "I", "R" and "time"
        (numpy arrays of length days + 1) and "R0_basic" (float).
        """
        n_sub = steps_per_day(self.dt)
        h = 1.0 / n_sub
        state = np.array([self.S0, self.E0, self.I0, self.R0_init], dtype=float)
        history = np.empty((self.days + 1, 4))
        history[0] = state
        for day in range(1, self.days + 1):
            for _ in range(n_sub):
                state = state + h * self._derivatives(state)
            history[day] = state
        if not np.all(np.isfinite(history)):
            raise ValueError("numerical instability: non-finite SEIR solution")
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": history[:, 0].copy(),
            "E": history[:, 1].copy(),
            "I": history[:, 2].copy(),
            "R": history[:, 3].copy(),
            "R0_basic": float(self.beta * (1.0 + self.epsilon) / self.gamma),
        }
