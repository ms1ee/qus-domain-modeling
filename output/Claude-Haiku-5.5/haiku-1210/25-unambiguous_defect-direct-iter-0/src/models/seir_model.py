"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (integrated with RK4)::

    dS/dt = -beta * r * S * (I + e * E) / N
    dE/dt =  beta * r * S * (I + e * E) / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``e`` is the infectiousness of exposed individuals (0 in the standard model).
The basic reproduction number is R0 = beta * r / gamma.
"""

import numpy as np

from models.integrators import rk4_integrate
from validation import require_nonnegative, require_positive, require_sum_equal

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "E0": 0,
    "I0": 1,
    "R0": 0,       # initial number of recovered individuals
    "days": 120,   # several months
    "dt": 0.1,
}


def make_seir_rhs(beta, r, sigma, gamma, N, e_infectivity=0.0):
    """Return the SEIR right-hand side function for RK4 integration.

    Parameters
    ----------
    e_infectivity : float
        Relative infectiousness of exposed individuals (0 = not infectious).
    """
    beta = float(beta)
    r = float(r)
    sigma = float(sigma)
    gamma = float(gamma)
    population = float(N)
    eps = float(e_infectivity)

    def rhs(y):
        s_comp, e_comp, i_comp, _ = y
        new_exposed = beta * r * s_comp * (i_comp + eps * e_comp) / population
        return np.array([
            -new_exposed,
            new_exposed - sigma * e_comp,
            sigma * e_comp - gamma * i_comp,
            gamma * i_comp,
        ])

    return rhs


class SEIRModel:
    """Standard SEIR model with contact rate r."""

    def __init__(self, config=None):
        user_values = dict(config or {})
        self.config = dict(DEFAULT_CONFIG)
        self.config.update(user_values)
        if "S0" in user_values:
            self.config["S0"] = user_values["S0"]
        else:
            # Default: everyone not in E, I or R is susceptible (S0 = N - 1 for PRD values).
            self.config["S0"] = (self.config["N"] - self.config["E0"]
                                 - self.config["I0"] - self.config["R0"])
        for key, value in self.config.items():
            setattr(self, key, value)
        self._validate()
        self.result = None

    def _validate(self):
        """Raise ``ValueError`` for invalid parameters or initial states."""
        require_positive("N", self.N)
        require_nonnegative("beta", self.beta)
        require_nonnegative("sigma", self.sigma)
        require_positive("gamma", self.gamma)
        require_nonnegative("r", self.r)
        require_nonnegative("S0", self.S0)
        require_nonnegative("E0", self.E0)
        require_nonnegative("I0", self.I0)
        require_nonnegative("R0", self.R0)
        require_sum_equal("N", self.N, {"S0": self.S0, "E0": self.E0,
                                        "I0": self.I0, "R0": self.R0})
        require_positive("days", self.days)
        require_positive("dt", self.dt)

    def basic_reproduction_number(self):
        """Return R0 = beta * r / gamma."""
        return float(self.beta) * float(self.r) / float(self.gamma)

    def run_simulation(self):
        """Integrate the model.

        Returns
        -------
        dict
            ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"time"`` arrays and the float
            ``"R0_basic"``.
        """
        self._validate()
        rhs = make_seir_rhs(self.beta, self.r, self.sigma, self.gamma, self.N)
        traj = rk4_integrate(rhs, [self.S0, self.E0, self.I0, self.R0], self.days, self.dt)
        self.result = {
            "time": np.arange(traj.shape[0]),
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "R0_basic": self.basic_reproduction_number(),
        }
        return self.result
