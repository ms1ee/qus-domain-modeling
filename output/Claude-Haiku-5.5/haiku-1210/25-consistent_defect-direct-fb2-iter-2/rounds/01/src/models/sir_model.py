"""Susceptible-Infectious-Recovered (SIR) model with parameter validation."""

import logging

import numpy as np

from models.numerics import integrate
from models.validation import check_sir_config, reproduction_number

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.05, "gamma": 0.1,
    "S0": None,  # None -> N - I0 - R0 (S0 = 9999 with the default I0 = 1, R0 = 0)
    "I0": 1, "R0": 0, "days": 100, "dt": 0.1,
}


class SIRModel:
    """
    SIR model: dS = -beta*S*I/N, dI = beta*S*I/N - gamma*I, dR = gamma*I.

    The config key R0 denotes the initial number of recovered individuals.
    The basic reproduction number is beta/gamma, see get_basic_reproduction_number().
    gamma = 0 is valid: recovery is disabled and the model reduces to the SI model.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        if cfg.get("S0") is None:
            try:
                cfg["S0"] = cfg["N"] - cfg["I0"] - cfg["R0"]
            except (TypeError, KeyError):
                cfg["S0"] = None  # reported as an invalid initial condition below
        errors = check_sir_config(cfg)
        if errors:
            raise ValueError("Invalid SIR model parameters: " + "; ".join(errors))
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])          # initial recovered count
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])
        if self.gamma == 0:
            logger.warning("gamma=0: recovery is disabled, the SIR model reduces to the SI model")
        if self.beta == 0:
            logger.warning("beta=0: no transmission, infection cannot spread")

    def get_basic_reproduction_number(self):
        """Basic reproduction number beta/gamma (inf when gamma=0 and beta>0)."""
        return reproduction_number(self.beta, self.gamma)

    def run_simulation(self):
        """Integrate the SIR system; returns daily S, I, R arrays plus the time axis."""
        N, beta, gamma = self.N, self.beta, self.gamma

        def rhs(y):
            s, i, _ = y
            new_cases = beta * s * i / N
            return np.array([-new_cases, new_cases - gamma * i, gamma * i])

        result = integrate(rhs, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {
            "S": result[:, 0],
            "I": result[:, 1],
            "R": result[:, 2],
            "time": np.arange(self.days + 1),
        }
