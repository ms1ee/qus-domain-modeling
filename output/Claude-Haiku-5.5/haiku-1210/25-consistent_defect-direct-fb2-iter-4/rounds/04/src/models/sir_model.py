"""SIR (Susceptible-Infectious-Recovered) model with parameter validation and edge-case handling."""

import logging

import numpy as np

from models._common import (check_population, check_rates, check_time_parameters,
                            derive_susceptible, integrate_ode, merge_config,
                            raise_on_errors)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,       # derived as N - I0 - R0 (= 9999 by default)
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


def validate_sir_config(cfg):
    """Detect parameter anomalies and raise ValueError with specific messages.

    Detected classes: negative values (including negative beta and gamma), zero recovery
    rate (gamma=0 makes R0 = beta/gamma undefined and is rejected with a clear message),
    out-of-range rates and initial conditions, abnormal initial conditions (sum != N),
    incorrect time parameters, abnormal population, and non-numeric parameters.
    """
    errors = []
    check_rates({"beta": cfg.get("beta"), "gamma": cfg.get("gamma")}, errors)
    gamma = cfg.get("gamma")
    if isinstance(gamma, (int, float)) and not isinstance(gamma, bool):
        if gamma == 0:
            errors.append("boundary condition: gamma=0 makes the basic reproduction number "
                          "R0 = beta/gamma undefined (division by zero); gamma must be > 0")
        elif gamma > 1:
            errors.append("out-of-range: gamma=%s exceeds 1 per day (recovery rate must be <= 1)"
                          % (gamma,))
    check_time_parameters(cfg.get("days"), cfg.get("dt"), errors)
    check_population(cfg.get("N"),
                     {"S": cfg.get("S0"), "I": cfg.get("I0"), "R": cfg.get("R0")}, errors)
    raise_on_errors("SIR", errors)


def _sir_rhs(y, t, N, beta, gamma):
    """SIR right-hand side with mass-action infection term beta*S*I/N."""
    S, I, R = y
    new_infections = beta * S * I / N
    return [-new_infections, new_infections - gamma * I, gamma * I]


class SIRModel:
    """Deterministic SIR model integrated with odeint."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        derive_susceptible(cfg, ["I0", "R0"])
        validate_sir_config(cfg)
        for key, value in cfg.items():
            setattr(self, key, value)

    def _current_config(self):
        return {key: getattr(self, key) for key in DEFAULT_CONFIG}

    def basic_reproduction_number(self):
        """Return R0 = beta/gamma (gamma must be positive; validated at construction)."""
        validate_sir_config(self._current_config())
        return float(self.beta) / float(self.gamma)

    def run_simulation(self):
        """Run the simulation; returns {"S", "I", "R"} arrays, one value per day (0..days)."""
        validate_sir_config(self._current_config())
        sol = integrate_ode(
            _sir_rhs, [self.S0, self.I0, self.R0], self.days, self.dt,
            args=(float(self.N), float(self.beta), float(self.gamma)),
        )
        return {"S": np.asarray(sol[:, 0]), "I": np.asarray(sol[:, 1]),
                "R": np.asarray(sol[:, 2])}
