"""Susceptible-Infected-Recovered (SIR) model with parameter validation.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

Config key ``R0`` is the initial number of recovered individuals; the basic
reproduction number is exposed as ``basic_reproduction_number = beta / gamma``.
"""

import numpy as np

from models.numerics import rk4_integrate
from validation import (
    MAX_RATE,
    check_finite,
    check_initial_conditions,
    check_non_negative,
    check_population,
    check_positive,
    check_time_parameters,
    merge_config,
)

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


def sir_derivatives(y, beta, gamma, N):
    """Right-hand side of the SIR model."""
    S, I = y[0], y[1]
    new_infections = beta * S * I / N
    recoveries = gamma * I
    return np.array([-new_infections, new_infections - recoveries, recoveries])


def validate_sir_config(config):
    """Validate an SIR configuration and return the normalised parameters.

    Detected anomalies include negative values, out-of-range parameters,
    abnormal initial conditions, incorrect time parameters, abnormal
    population values and the gamma = 0 division-by-zero edge case.
    """
    cfg = merge_config(DEFAULT_CONFIG, config)
    N = check_population(cfg["N"])
    beta = check_non_negative("beta", cfg["beta"], upper=MAX_RATE)

    gamma = check_finite("gamma", cfg["gamma"])
    if gamma == 0:
        raise ValueError(
            "Parameter 'gamma' is 0: the basic reproduction number R0 = beta/gamma "
            "would divide by zero. Use a recovery rate gamma > 0."
        )
    gamma = check_positive("gamma", gamma, upper=MAX_RATE)

    S0 = check_non_negative("S0", cfg["S0"])
    I0 = check_non_negative("I0", cfg["I0"])
    R0_init = check_non_negative("R0", cfg["R0"])
    check_initial_conditions(N, {"S0": S0, "I0": I0, "R0": R0_init})

    days, dt = check_time_parameters(cfg["days"], cfg["dt"])
    return {
        "N": N,
        "beta": beta,
        "gamma": gamma,
        "S0": S0,
        "I0": I0,
        "R0": R0_init,
        "days": days,
        "dt": dt,
    }


class SIRModel:
    """SIR model simulation with validated parameters."""

    def __init__(self, config=None):
        params = validate_sir_config(config)
        self.N = params["N"]
        self.beta = params["beta"]
        self.gamma = params["gamma"]
        self.S0 = params["S0"]
        self.I0 = params["I0"]
        self.R0 = params["R0"]  # initial recovered count
        self.days = params["days"]
        self.dt = params["dt"]
        self.basic_reproduction_number = self.beta / self.gamma

    def run_simulation(self):
        """Run the simulation; returns daily S, I, R arrays (day 0 .. days)."""
        traj = rk4_integrate(
            lambda y: sir_derivatives(y, self.beta, self.gamma, self.N),
            [self.S0, self.I0, self.R0],
            self.days,
            self.dt,
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
