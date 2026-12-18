"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

dS/dt = -beta * S * I / N
dE/dt =  beta * S * I / N - sigma * E
dI/dt =  sigma * E - gamma * I
dR/dt =  gamma * I

The model is advanced with explicit Euler steps of length dt (a day is split
into round(1/dt) steps) and sampled once per day.
"""

import numpy as np

from models._checks import (
    check_days,
    check_dt,
    check_nonnegative,
    check_population_split,
    check_positive,
    merge_config,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
}


class SEIRModel:
    """Deterministic SEIR model with a 160-day default horizon."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        if cfg["S0"] is None:
            self.S0 = check_nonnegative("S0", self.N - self.E0 - self.I0 - self.R0)
        else:
            self.S0 = check_nonnegative("S0", cfg["S0"])
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        check_population_split(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0},
        )
        self.basic_reproduction_number = self.beta / self.gamma

    def run_simulation(self):
        """Simulate the model; returns S, E, I, R, time and the basic reproduction number."""
        population = self.N
        beta, sigma, gamma = self.beta, self.sigma, self.gamma
        steps_per_day = max(1, int(round(1.0 / self.dt)))
        h = 1.0 / steps_per_day

        state = np.array([self.S0, self.E0, self.I0, self.R0], dtype=float)
        traj = np.empty((self.days + 1, 4), dtype=float)
        traj[0] = state
        for day in range(1, self.days + 1):
            for _ in range(steps_per_day):
                s, e, i, r = state
                new_exposed = beta * s * i / population
                d_s = -new_exposed
                d_e = new_exposed - sigma * e
                d_i = sigma * e - gamma * i
                d_r = gamma * i
                state = np.maximum(
                    state + h * np.array([d_s, d_e, d_i, d_r]), 0.0
                )
            traj[day] = state

        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "R0_basic": float(self.basic_reproduction_number),
        }
