"""Susceptible-Infectious-Recovered (SIR) model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta / gamma.
"""
import numpy as np

from models.base_model import InfectiousDiseaseModel, merge_config
from numerics import rk4_integrate, sample_daily
from validation import (
    check_initial_conditions,
    check_non_negative,
    check_population,
    check_time_parameters,
    is_real,
    raise_if_invalid,
)

MAX_RATE = 10.0  # plausible upper bound for per-day rates

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,      # None -> N - I0 - R0
    "I0": 1,
    "R0": 0,         # initial number of recovered individuals
    "days": 100,
    "dt": 0.1,
}


def validate_sir_config(cfg):
    """Return a list of validation error messages for an SIR configuration.

    Detects: invalid types, negative rates, out-of-range rates, gamma=0 (R0 undefined),
    abnormal initial conditions, incorrect time parameters and abnormal population.
    """
    errors = []
    check_population(cfg["N"], errors)
    beta_ok = check_non_negative("beta", cfg["beta"], errors)
    gamma_ok = check_non_negative("gamma", cfg["gamma"], errors)
    if beta_ok and cfg["beta"] > MAX_RATE:
        errors.append(f"out-of-range parameter: beta={cfg['beta']} exceeds {MAX_RATE}")
    if gamma_ok and cfg["gamma"] > MAX_RATE:
        errors.append(f"out-of-range parameter: gamma={cfg['gamma']} exceeds {MAX_RATE}")
    if gamma_ok and cfg["gamma"] == 0:
        errors.append("invalid parameter: gamma=0 makes R0 = beta/gamma undefined; gamma must be > 0")
    check_initial_conditions(
        cfg["N"],
        {"S0": cfg["S0"], "I0": cfg["I0"], "R0 (initial recovered)": cfg["R0"]},
        errors,
    )
    check_time_parameters(cfg["days"], cfg["dt"], errors)
    return errors


class SIRModel(InfectiousDiseaseModel):
    """Deterministic SIR model integrated with RK4."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        if cfg["S0"] is None and all(is_real(cfg[k]) for k in ("N", "I0", "R0")):
            cfg["S0"] = cfg["N"] - cfg["I0"] - cfg["R0"]
        raise_if_invalid(validate_sir_config(cfg), "SIR model")
        super().__init__("SIR", int(cfg["N"]), int(cfg["days"]))
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.initial_recovered = float(cfg["R0"])
        self.dt = float(cfg["dt"])
        self.config = cfg

    @property
    def basic_reproduction_number(self):
        """R0 = beta / gamma; raises ValueError instead of dividing by zero."""
        if self.gamma <= 0:
            raise ValueError("cannot compute R0 = beta/gamma: gamma must be > 0 (got 0)")
        return self.beta / self.gamma

    def run_simulation(self):
        """Return {"time", "S", "I", "R"} arrays with one value per day."""
        raise_if_invalid(validate_sir_config(self.config), "SIR model")
        N = float(self.N)

        def rhs(_t, y):
            s, i, _r = y
            infection = self.beta * s * i / N
            return np.array([-infection, infection - self.gamma * i, self.gamma * i])

        y0 = [self.S0, self.I0, self.initial_recovered]
        _, states = rk4_integrate(rhs, y0, self.simulation_days, self.dt)
        daily = sample_daily(states, self.dt, self.simulation_days)
        return {
            "time": np.arange(self.simulation_days + 1, dtype=float),
            "S": daily[:, 0],
            "I": daily[:, 1],
            "R": daily[:, 2],
        }
