"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Dynamics (per day), with infection pressure lambda = beta * r * S * I / N:
    dS/dt = -lambda
    dE/dt =  lambda - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

If ``latent_infectious`` is True, exposed individuals also contribute to the
infection pressure: lambda = beta * r * S * (I + E) / N.  This is used by the
latent-period comparison study.
"""

import numpy as np

from models.base import (
    is_finite_number,
    nonnegative_issues,
    population_issues,
    raise_if_invalid,
    rk4_integrate,
    time_parameter_issues,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectious": False,
}


class SEIRModel:
    """SEIR model with optional infectiousness during the incubation period."""

    def __init__(self, config=None):
        self.config = dict(DEFAULT_CONFIG)
        self.config.update(config or {})
        self.N = self.config["N"]
        self.beta = self.config["beta"]
        self.sigma = self.config["sigma"]
        self.gamma = self.config["gamma"]
        self.r = self.config["r"]
        self.S0 = self.config["S0"]
        self.E0 = self.config["E0"]
        self.I0 = self.config["I0"]
        self.R0 = self.config["R0"]
        self.days = self.config["days"]
        self.dt = self.config["dt"]
        self.latent_infectious = bool(self.config["latent_infectious"])
        raise_if_invalid(self.validate(), "SEIR")

    def validate(self):
        """Return the list of (issue_type, message) found in the parameters."""
        issues = population_issues(self.N, {"S0": self.S0, "E0": self.E0,
                                            "I0": self.I0, "R0": self.R0})
        issues += time_parameter_issues(self.days, self.dt)
        issues += nonnegative_issues({"beta": self.beta, "sigma": self.sigma,
                                      "gamma": self.gamma, "r": self.r})
        if is_finite_number(self.gamma) and self.gamma == 0:
            issues.append(("division_by_zero",
                           "recovery rate gamma=0 makes R0 undefined (division by zero)"))
        return issues

    def basic_reproduction_number(self):
        """Return R0 = beta * r / gamma (contact-adjusted basic reproduction number)."""
        if not is_finite_number(self.gamma) or self.gamma <= 0:
            raise ValueError(f"cannot compute R0: gamma={self.gamma} must be > 0")
        return float(self.beta) * float(self.r) / float(self.gamma)

    def run_simulation(self):
        """Integrate the SEIR model.

        Returns
        -------
        dict
            "S", "E", "I", "R", "time" numpy arrays (one value per day) and
            "R0_basic": float basic reproduction number.
        """
        raise_if_invalid(self.validate(), "SEIR")
        population = float(self.N)
        rate = float(self.beta) * float(self.r)
        sigma = float(self.sigma)
        gamma = float(self.gamma)
        latent = self.latent_infectious

        def deriv(y):
            s_val, e_val, i_val, _ = y
            source = i_val + e_val if latent else i_val
            infection = rate * s_val * source / population
            return np.array([-infection,
                             infection - sigma * e_val,
                             sigma * e_val - gamma * i_val,
                             gamma * i_val])

        traj = rk4_integrate(deriv, [self.S0, self.E0, self.I0, self.R0],
                             int(self.days), float(self.dt))
        days = int(self.days)
        return {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": np.arange(days + 1, dtype=float) * float(self.dt) if float(self.dt) <= 1
            else np.arange(days + 1, dtype=float),
            "R0_basic": self.basic_reproduction_number(),
        }
