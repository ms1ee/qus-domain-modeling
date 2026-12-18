"""SI (Susceptible-Infectious) model with contact-driven transmission.

Equations:
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N

Config keys (interface names): N, beta, r, S0, I0, days, dt.  The domain-model
names (total_population, contact_rate, initial_susceptible,
initial_infectious, simulation_days) are accepted as aliases when the interface
key is absent.
"""

import numpy as np

from config import DEFAULT_CONFIG
from models.ode_solver import rk4_integrate
from utils import get_logger
from validation import (
    check_conservation,
    check_nonnegative_series,
    check_total_population,
    require_nonnegative,
    require_positive,
    to_float,
    validate_time_settings,
)

logger = get_logger(__name__)

ALIASES = {
    "N": "total_population",
    "r": "contact_rate",
    "S0": "initial_susceptible",
    "I0": "initial_infectious",
    "days": "simulation_days",
}


class SIModel:
    """SI epidemic model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config=None):
        """Create the model.

        config keys: N, beta, r, S0, I0, days, dt.  If S0 is not given it is
        derived as N - I0.
        """
        cfg = dict(DEFAULT_CONFIG["si"])
        user = dict(config or {})
        for key, alias in ALIASES.items():
            if key not in user and alias in user:
                user[key] = user[alias]
        cfg.update(user)
        if "S0" not in user:
            cfg["S0"] = cfg["N"] - cfg["I0"]
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.validate()

    def validate(self):
        """Validate all parameters; raise ValueError on invalid values."""
        self.N = require_positive("N", self.N)
        self.beta = require_nonnegative("beta", self.beta)
        self.r = require_nonnegative("r", self.r)
        self.S0 = require_nonnegative("S0", self.S0)
        self.I0 = require_nonnegative("I0", self.I0)
        check_total_population(self.N, {"S0": self.S0, "I0": self.I0})
        self.days = validate_time_settings(self.days, self.dt)
        self.dt = to_float("dt", self.dt)

    def run_simulation(self):
        """Integrate the model.

        Returns a dict with numpy arrays "S" and "I" (one value per day,
        day 0 to day ``days``).
        """
        self.validate()
        N, beta, r = self.N, self.beta, self.r

        def rhs(y):
            s_val, i_val = y
            infection = beta * r * s_val * i_val / N
            return np.array([-infection, infection])

        out = rk4_integrate(rhs, [self.S0, self.I0], self.days, self.dt)
        result = {"S": out[:, 0].copy(), "I": out[:, 1].copy()}
        check_nonnegative_series("SI", np.concatenate([result["S"], result["I"]]))
        check_conservation("SI", [result["S"], result["I"]], N)
        return result
