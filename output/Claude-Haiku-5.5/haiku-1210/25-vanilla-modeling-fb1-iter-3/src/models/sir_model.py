"""Susceptible-Infectious-Recovered (SIR) model with parameter validation.

Dynamics (per day):
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma.  Note that the config key
``R0`` is the initial number of recovered individuals (as specified by the
interface); the reproduction number is available via
``basic_reproduction_number()``.
"""

import numpy as np

from models.base import (
    is_finite_number,
    population_issues,
    raise_if_invalid,
    rk4_integrate,
    time_parameter_issues,
)

MAX_BETA = 10.0  # upper bound of a plausible per-day transmission rate

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


def validate_sir_config(cfg):
    """Return a list of (issue_type, message) tuples for an SIR configuration.

    Detected anomaly types: abnormal population, abnormal initial conditions
    (negative or inconsistent values), incorrect time parameters, negative
    parameters, out-of-range parameters, and division by zero (gamma = 0).
    """
    issues = population_issues(cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"], "R0": cfg["R0"]})
    issues += time_parameter_issues(cfg["days"], cfg["dt"])
    beta = cfg["beta"]
    gamma = cfg["gamma"]
    for name, value in (("beta", beta), ("gamma", gamma)):
        if not is_finite_number(value):
            issues.append(("invalid_parameter",
                           f"{name} must be a finite number, got {value!r}"))
    if is_finite_number(beta):
        if beta < 0:
            issues.append(("negative_parameter",
                           f"transmission rate beta={beta} is negative; beta must be >= 0"))
        elif beta > MAX_BETA:
            issues.append(("out_of_range_parameter",
                           f"transmission rate beta={beta} is outside the plausible range [0, {MAX_BETA}]"))
    if is_finite_number(gamma):
        if gamma < 0:
            issues.append(("negative_parameter",
                           f"recovery rate gamma={gamma} is negative; gamma must be > 0"))
        elif gamma == 0:
            issues.append(("division_by_zero",
                           "recovery rate gamma=0 makes the basic reproduction number "
                           "R0=beta/gamma undefined (division by zero); gamma must be > 0"))
    return issues


class SIRModel:
    """SIR model integrated with RK4 and guarded by parameter validation."""

    def __init__(self, config=None):
        self.config = dict(DEFAULT_CONFIG)
        self.config.update(config or {})
        self.N = self.config["N"]
        self.beta = self.config["beta"]
        self.gamma = self.config["gamma"]
        self.S0 = self.config["S0"]
        self.I0 = self.config["I0"]
        self.R0 = self.config["R0"]  # initial recovered count
        self.days = self.config["days"]
        self.dt = self.config["dt"]
        self.validation_issues = self.validate()
        raise_if_invalid(self.validation_issues, "SIR")

    def _current_config(self):
        """Return the parameters currently stored on the instance."""
        return {"N": self.N, "beta": self.beta, "gamma": self.gamma,
                "S0": self.S0, "I0": self.I0, "R0": self.R0,
                "days": self.days, "dt": self.dt}

    def validate(self):
        """Return the list of (issue_type, message) found in the current parameters."""
        return validate_sir_config(self._current_config())

    def basic_reproduction_number(self):
        """Return R0 = beta / gamma; raises ValueError when gamma <= 0."""
        if not is_finite_number(self.gamma) or self.gamma <= 0:
            raise ValueError(f"cannot compute R0 = beta/gamma: gamma={self.gamma} must be > 0")
        return float(self.beta) / float(self.gamma)

    def run_simulation(self):
        """Integrate the SIR model.

        Returns
        -------
        dict
            "S", "I", "R" numpy arrays with one value per day from day 0 to ``days``.
        """
        raise_if_invalid(self.validate(), "SIR")
        population = float(self.N)
        beta = float(self.beta)
        gamma = float(self.gamma)

        def deriv(y):
            s_val, i_val, _ = y
            infection = beta * s_val * i_val / population
            recovery = gamma * i_val
            return np.array([-infection, infection - recovery, recovery])

        traj = rk4_integrate(deriv, [self.S0, self.I0, self.R0], int(self.days), float(self.dt))
        return {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]}
