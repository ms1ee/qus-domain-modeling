"""Deterministic SIR (Susceptible-Infectious-Recovered) model.

Equations: dS/dt = -beta*S*I/N, dI/dt = beta*S*I/N - gamma*I, dR/dt = gamma*I.
With gamma = 0 the model reduces to the SI model (no recovery); this case is
accepted, reported with a warning and the basic reproduction number is
returned as infinity instead of dividing by zero.
"""

import logging
import warnings

import numpy as np

from models.utils import (default_susceptible, merge_config, raise_on_errors,
                          rk4_integrate, validate_initial_conditions,
                          validate_population, validate_rates,
                          validate_time_parameters)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.05, "gamma": 0.1, "I0": 1, "R0": 0,
    "days": 100, "dt": 1.0,
}
# Plausibility bounds for per-day rates; larger values are reported as out of range.
UPPER_BOUNDS = {"beta": 10.0, "gamma": 10.0}
# Largest integration substep (days) used to keep RK4 stable for fast rates.
MAX_SUBSTEP = 0.1

GAMMA_ZERO_MESSAGE = ("gamma=0: recovery is disabled, the SIR model reduces to the SI model "
                      "and the basic reproduction number R0 = beta/gamma is infinite.")


class SIRModel:
    """SIR model. ``R0`` in the configuration is the initial recovered count."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        explicit_s0 = config is not None and "S0" in config
        if not explicit_s0:
            cfg["S0"] = default_susceptible(cfg["N"], [cfg["I0"], cfg["R0"]])
        self.config = cfg
        for key, value in cfg.items():
            setattr(self, key, value)
        self._validate()
        if self.gamma == 0:
            logger.warning(GAMMA_ZERO_MESSAGE)
            warnings.warn(GAMMA_ZERO_MESSAGE, UserWarning, stacklevel=2)

    def _validate(self):
        """Detect parameter anomalies and raise ValueError with specific messages."""
        errors = []
        errors += validate_population(self.N)
        errors += validate_rates({"beta": self.beta, "gamma": self.gamma}, UPPER_BOUNDS)
        errors += validate_initial_conditions(
            self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0}
        )
        errors += validate_time_parameters(self.days, self.dt)
        raise_on_errors(errors)

    def basic_reproduction_number(self):
        """Return R0 = beta / gamma; returns inf when gamma = 0 (no division by zero)."""
        if float(self.gamma) == 0.0:
            logger.warning(GAMMA_ZERO_MESSAGE)
            return float("inf")
        return float(self.beta) / float(self.gamma)

    def run_simulation(self):
        """Return {"S", "I", "R"} arrays with one value per day from day 0 to ``days``."""
        self._validate()
        beta, gamma, N = float(self.beta), float(self.gamma), float(self.N)

        def deriv(y):
            S, I, _ = y
            new_infections = beta * S * I / N
            return np.array([-new_infections,
                             new_infections - gamma * I,
                             gamma * I])

        # Keep the explicit RK4 step small relative to the fastest rate so that
        # large (but allowed) beta or gamma values do not make the solution blow up.
        rate_scale = max(beta, gamma, 0.0)
        max_step = MAX_SUBSTEP / rate_scale if rate_scale > 0 else None

        y0 = [float(self.S0), float(self.I0), float(self.R0)]
        traj = rk4_integrate(deriv, y0, int(self.days), float(self.dt), max_step=max_step)
        return {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]}
