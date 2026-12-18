"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

dS/dt = -beta * S * I / N
dE/dt =  beta * S * I / N - sigma * E
dI/dt =  sigma * E - gamma * I
dR/dt =  gamma * I

The system is solved accurately with scipy's LSODA integrator and sampled once
per day. The step parameter dt is validated and kept in the configuration.
"""

import numpy as np
from scipy.integrate import solve_ivp

from models._checks import (
    check_days,
    check_dt,
    check_nonnegative,
    check_population_split,
    check_positive,
    merge_config,
)

# Defaults follow the PRD: N = 10000, S0 = N - 1, E0 = 0, I0 = 1, R0 = 0.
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

        def rhs(_t, y):
            s, e, i, _r = y
            new_exposed = beta * s * i / population
            return [
                -new_exposed,
                new_exposed - sigma * e,
                sigma * e - gamma * i,
                gamma * i,
            ]

        t_eval = np.arange(self.days + 1, dtype=float)
        sol = solve_ivp(
            rhs,
            (0.0, float(self.days)),
            [self.S0, self.E0, self.I0, self.R0],
            t_eval=t_eval,
            method="LSODA",
            rtol=1e-9,
            atol=1e-9,
        )
        if not sol.success or sol.y.shape[1] != self.days + 1:
            raise RuntimeError(f"SEIR integration failed: {sol.message}")
        traj = np.maximum(sol.y.T, 0.0)

        return {
            "time": t_eval,
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "R0_basic": float(self.basic_reproduction_number),
        }
