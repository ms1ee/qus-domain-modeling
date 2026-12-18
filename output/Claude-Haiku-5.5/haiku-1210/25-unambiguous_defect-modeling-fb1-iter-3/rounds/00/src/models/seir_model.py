"""SEIR (Susceptible-Exposed-Infectious-Recovered) model.

Equations (lam is the force of infection):
    lam = beta * contact_rate * (I + latent_infectiousness * E) / N
    dS/dt = -lam * S
    dE/dt =  lam * S - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta * contact_rate / gamma.
``latent_infectiousness`` = 0 means exposed individuals are not infectious.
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


class SEIRModel:
    """SEIR epidemic model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config=None):
        """Create the model.

        config=None uses the PRD parameters (N=10000, S0=N-1, E0=0, I0=1, R0=0).
        Recognised keys: N, beta, sigma, gamma, contact_rate, S0, E0, I0, R0,
        days, dt, latent_infectiousness.  If S0 is not given it is derived.
        """
        cfg = dict(DEFAULT_CONFIG["seir"])
        user = dict(config or {})
        cfg.update(user)
        if "S0" not in user:
            cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.sigma = cfg["sigma"]
        self.gamma = cfg["gamma"]
        self.contact_rate = cfg["contact_rate"]
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.latent_infectiousness = cfg["latent_infectiousness"]
        self.validate()

    def validate(self):
        """Validate all parameters; raise ValueError on invalid values."""
        self.N = require_positive("N", self.N)
        self.beta = require_nonnegative("beta", self.beta)
        self.sigma = require_positive("sigma", self.sigma)
        self.gamma = require_positive("gamma", self.gamma)
        self.contact_rate = require_nonnegative("contact_rate", self.contact_rate)
        self.latent_infectiousness = require_nonnegative(
            "latent_infectiousness", self.latent_infectiousness
        )
        self.S0 = require_nonnegative("S0", self.S0)
        self.E0 = require_nonnegative("E0", self.E0)
        self.I0 = require_nonnegative("I0", self.I0)
        self.R0 = require_nonnegative("R0", self.R0)
        check_total_population(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0},
        )
        self.days = validate_time_settings(self.days, self.dt)
        self.dt = to_float("dt", self.dt)

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number beta * contact_rate / gamma."""
        return self.beta * self.contact_rate / self.gamma

    def run_simulation(self):
        """Integrate the model.

        Returns a dict with numpy arrays "S", "E", "I", "R", "time" and the
        float "R0_basic".
        """
        self.validate()
        N = self.N
        beta, sigma, gamma = self.beta, self.sigma, self.gamma
        contact, k_latent = self.contact_rate, self.latent_infectiousness

        def rhs(y):
            s_val, e_val, i_val, _ = y
            lam = beta * contact * (i_val + k_latent * e_val) / N
            new_exposed = lam * s_val
            return np.array([
                -new_exposed,
                new_exposed - sigma * e_val,
                sigma * e_val - gamma * i_val,
                gamma * i_val,
            ])

        init = [self.S0, self.E0, self.I0, self.R0]
        out = rk4_integrate(rhs, init, self.days, self.dt)
        result = {
            "S": out[:, 0].copy(),
            "E": out[:, 1].copy(),
            "I": out[:, 2].copy(),
            "R": out[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
        arrays = [result["S"], result["E"], result["I"], result["R"]]
        check_nonnegative_series("SEIR", np.concatenate(arrays))
        check_conservation("SEIR", arrays, N)
        return result
