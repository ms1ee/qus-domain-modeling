"""SEIR model with isolation mechanisms (PRD section 2.3).

Compartments (index order):
    S  susceptible            E  exposed            I  infectious
    Sq susceptible isolated   Eq exposed isolated   H  hospitalised
    R  recovered

Transitions (rate in brackets):
    S  -> E   infection            beta*S*I/N
    S  -> Sq  isolation of S       q*S
    Sq -> S   release from iso.    lambda_val*Sq
    E  -> I   progression          sigma*E
    E  -> Eq  exposed isolation    alpha*E
    Eq -> I   progression of Eq    deltaH*Eq
    I  -> H   hospitalisation      deltaI*I
    I  -> R   recovery             gamma*I
    H  -> R   hospital recovery    gammaI*H

Any rate set to 0 disables the corresponding transition.
"""

import numpy as np

from models.integrator import euler_integrate
from validation import (check_nonnegative, check_population, check_positive,
                        check_time_params, merge_config)

STATES = ("S", "E", "I", "Sq", "Eq", "H", "R")

DEFAULT_CONFIG = {
    "N": 58500000,
    "beta": 0.3,
    "sigma": 0.2,
    "gamma": 0.1,
    "q": 1e-6,
    "deltaI": 0.13,
    "gammaI": 0.007,
    "lambda_val": 0.05,
    "deltaH": 0.1,
    "alpha": 0.1,
    "E0": 800,
    "I0": 400,
    "Sq0": 0,
    "Eq0": 0,
    "H0": 0,
    "R0": 0,
    "days": 70,
    "dt": 1.0,
}


class IsolationSEIRModel:
    """Seven-compartment SEIR model with susceptible and exposed isolation."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.gamma = check_nonnegative("gamma", cfg["gamma"])
        self.q = check_nonnegative("q", cfg["q"])
        self.deltaI = check_nonnegative("deltaI", cfg["deltaI"])
        self.gammaI = check_nonnegative("gammaI", cfg["gammaI"])
        self.lambda_val = check_nonnegative("lambda_val", cfg["lambda_val"])
        self.deltaH = check_nonnegative("deltaH", cfg["deltaH"])
        self.alpha = check_nonnegative("alpha", cfg["alpha"])
        self.days = cfg["days"]
        self.dt = cfg["dt"]

        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.Sq0 = check_nonnegative("Sq0", cfg["Sq0"])
        self.Eq0 = check_nonnegative("Eq0", cfg["Eq0"])
        self.H0 = check_nonnegative("H0", cfg["H0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        if "S0" in cfg:
            self.S0 = check_nonnegative("S0", cfg["S0"])
        else:
            self.S0 = (self.N - self.E0 - self.I0 - self.Sq0
                       - self.Eq0 - self.H0 - self.R0)
        check_population(self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0,
                                  "Sq0": self.Sq0, "Eq0": self.Eq0,
                                  "H0": self.H0, "R0": self.R0})
        check_time_params(self.days, self.dt)
        self.initial_state = np.array([self.S0, self.E0, self.I0, self.Sq0,
                                       self.Eq0, self.H0, self.R0], dtype=float)
        self.time = None
        self.trajectory = None
        for name in STATES:
            setattr(self, name, None)

    def _derivative(self, y):
        """Right-hand side of the seven-compartment system."""
        s, e, i, sq, eq, h, r = y
        n = self.N
        flows = (
            (0, 1, self.beta * s * i / n),
            (0, 3, self.q * s),
            (3, 0, self.lambda_val * sq),
            (1, 2, self.sigma * e),
            (1, 4, self.alpha * e),
            (4, 2, self.deltaH * eq),
            (2, 5, self.deltaI * i),
            (2, 6, self.gamma * i),
            (5, 6, self.gammaI * h),
        )
        dy = np.zeros(len(STATES))
        for src, dst, rate in flows:
            dy[src] -= rate
            dy[dst] += rate
        return dy

    def solve_ode(self):
        """Integrate the model and store results in attributes.

        Sets the attributes S, E, I, Sq, Eq, H, R (numpy arrays with one
        value per day) and ``time``.
        """
        self.trajectory = euler_integrate(self._derivative, self.initial_state,
                                          self.days, self.dt)
        self.time = np.arange(self.trajectory.shape[0], dtype=float)
        for index, name in enumerate(STATES):
            setattr(self, name, self.trajectory[:, index])
