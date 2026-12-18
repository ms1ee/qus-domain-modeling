"""SIR (Susceptible-Infectious-Recovered) model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
The basic reproduction number is R0 = beta / gamma.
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


class SIRModel:
    """SIR epidemic model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config=None):
        """Create the model.

        config keys: N, beta, gamma, S0, I0, R0 (initial recovered count),
        days, dt.  If S0 is not given it is derived as N - I0 - R0.

        Invalid parameters (negative transmission rate, zero or negative
        recovery rate, inconsistent initial counts) raise ValueError.
        """
        cfg = dict(DEFAULT_CONFIG["sir"])
        user = dict(config or {})
        cfg.update(user)
        if "S0" not in user:
            cfg["S0"] = cfg["N"] - cfg["I0"] - cfg["R0"]
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.gamma = cfg["gamma"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.initial_recovered = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.basic_reproduction_number = float("nan")
        self.validate()

    def validate(self):
        """Validate parameters and refresh derived quantities.

        Raises ValueError with a descriptive message for invalid parameters.
        """
        self.N = require_positive("population N", self.N)
        self.beta = require_nonnegative("transmission rate beta", self.beta)
        self.gamma = require_positive(
            "recovery rate gamma (must be positive; zero recovery is not allowed)",
            self.gamma,
        )
        self.S0 = require_nonnegative("initial susceptible S0", self.S0)
        self.I0 = require_nonnegative("initial infectious I0", self.I0)
        self.initial_recovered = require_nonnegative(
            "initial recovered R0", self.initial_recovered)
        check_total_population(
            self.N,
            {"S0": self.S0, "I0": self.I0, "R0": self.initial_recovered},
        )
        self.days = validate_time_settings(self.days, self.dt)
        self.dt = to_float("dt", self.dt)
        self.basic_reproduction_number = self.beta / self.gamma

    def run_simulation(self):
        """Integrate the model.

        Returns a dict with numpy arrays "S", "I", "R" (one value per day).
        """
        self.validate()
        N, beta, gamma = self.N, self.beta, self.gamma

        def rhs(y):
            s_val, i_val, _ = y
            new_infections = beta * s_val * i_val / N
            return np.array([-new_infections, new_infections - gamma * i_val, gamma * i_val])

        init = [self.S0, self.I0, self.initial_recovered]
        out = rk4_integrate(rhs, init, self.days, self.dt)
        result = {"S": out[:, 0].copy(), "I": out[:, 1].copy(), "R": out[:, 2].copy()}
        check_nonnegative_series("SIR", np.concatenate([result["S"], result["I"], result["R"]]))
        check_conservation("SIR", [result["S"], result["I"], result["R"]], N)
        return result
