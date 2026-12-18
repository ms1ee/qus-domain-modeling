"""Susceptible-Infectious-Recovered (SIR) model with parameter validation."""

import warnings

import numpy as np

from models.base import (
    check_non_negative,
    check_population,
    check_time_parameters,
    check_upper_bound,
    derive_susceptible,
    merge_config,
    raise_if_errors,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1,
}

# Rates are per-day probability-like quantities, so values above 1 are out of range.
BETA_UPPER_BOUND = 1.0
GAMMA_UPPER_BOUND = 1.0

GAMMA_ZERO_MESSAGE = (
    "gamma=0: recovery is disabled, the model reduces to the SI model; "
    "basic reproduction number R0 = beta/gamma is infinite"
)


def validate_sir_config(cfg=None):
    """Detect parameter anomalies and return a list of specific error messages.

    Accepts a partial configuration: missing keys take the default values (and S0
    is derived from N when not given). Checks: negative rates (negative values),
    rates above plausible bounds (out-of-range), initial conditions not summing
    to N (abnormal initial conditions), non-numeric or non-positive N (abnormal
    population) and invalid days/dt (incorrect time parameters).
    """
    user = cfg if cfg is not None else {}
    full = merge_config(DEFAULT_CONFIG, user)
    full = derive_susceptible(full, user, ["I0", "R0"])
    errors = []
    check_non_negative("beta", full["beta"], errors)
    check_non_negative("gamma", full["gamma"], errors)
    check_upper_bound("beta", full["beta"], BETA_UPPER_BOUND, errors)
    check_upper_bound("gamma", full["gamma"], GAMMA_UPPER_BOUND, errors)
    check_population(
        full["N"],
        {"S0": full["S0"], "I0": full["I0"], "R0": full["R0"]},
        errors,
    )
    check_time_parameters(full["days"], full["dt"], errors)
    return errors


class SIRModel:
    """SIR model: dS = -beta*S*I/N, dI = beta*S*I/N - gamma*I, dR = gamma*I.

    The config key R0 is the initial recovered count. The basic reproduction
    number beta/gamma is stored in basic_reproduction_number. gamma = 0 is valid
    and reduces the model to SI (basic_reproduction_number is infinite).
    """

    def __init__(self, config=None):
        user = config if config is not None else {}
        cfg = merge_config(DEFAULT_CONFIG, user)
        cfg = derive_susceptible(cfg, user, ["I0", "R0"])
        raise_if_errors(validate_sir_config(user), "SIR")
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.gamma = cfg["gamma"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = int(cfg["days"])
        self.dt = cfg["dt"]
        self.warnings = []
        if self.gamma == 0:
            self.warnings.append(GAMMA_ZERO_MESSAGE)
            warnings.warn(GAMMA_ZERO_MESSAGE, UserWarning, stacklevel=2)
            self.basic_reproduction_number = float("inf")
        else:
            self.basic_reproduction_number = self.beta / self.gamma

    def run_simulation(self):
        """Integrate the model and return daily arrays S, I, R (day 0 .. days)."""
        population = self.N
        beta = self.beta
        gamma = self.gamma

        def deriv(y):
            s, i, _ = y
            infection = beta * s * i / population
            recovery = gamma * i
            return np.array([-infection, infection - recovery, recovery])

        traj = rk4_integrate(deriv, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": traj[:, 0],
            "I": traj[:, 1],
            "R": traj[:, 2],
        }
