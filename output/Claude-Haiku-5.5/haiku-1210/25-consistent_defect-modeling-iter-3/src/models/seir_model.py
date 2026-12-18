"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model.

Equations (contact rate r, transmission rate beta, incubation-to-infection
rate sigma, recovery rate gamma)::

    force  = beta * r * S * (I + eps * E) / N
    dS/dt  = -force
    dE/dt  =  force - sigma * E
    dI/dt  =  sigma * E - gamma * I
    dR/dt  =  gamma * I

``eps`` (``exposed_infectiousness``) is 0 by default, i.e. exposed individuals
are not infectious. Setting eps > 0 models infectiousness during the incubation
period and is used by the latent-period comparison.
"""

import math

import numpy as np

from .validation import ParameterValidator

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": 9999,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
    "exposed_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model with validated parameters.

    ``config=None`` uses the PRD parameters: N=10000, S0=N-1, E0=0, I0=1, R0=0.
    In the configuration ``R0`` is the initial recovered count.
    """

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)
        if "S0" not in user:
            try:
                cfg["S0"] = cfg["N"] - cfg["E0"] - cfg["I0"] - cfg["R0"]
            except TypeError:
                pass  # validation below reports the bad value
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.sigma = cfg["sigma"]
        self.gamma = cfg["gamma"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.R0 = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.exposed_infectiousness = cfg["exposed_infectiousness"]
        self._validate()

    def _validate(self):
        """Validate parameters and refresh derived quantities."""
        validator = ParameterValidator()
        self.N = validator.positive_integer("N", self.N)
        self.beta = validator.non_negative("beta", self.beta)
        self.sigma = validator.non_negative("sigma", self.sigma)
        self.gamma = validator.non_negative("gamma", self.gamma)
        self.r = validator.non_negative("r", self.r)
        self.exposed_infectiousness = validator.non_negative(
            "exposed_infectiousness", self.exposed_infectiousness
        )
        self.S0 = validator.non_negative("S0", self.S0)
        self.E0 = validator.non_negative("E0", self.E0)
        self.I0 = validator.non_negative("I0", self.I0)
        self.R0 = validator.non_negative("R0", self.R0)
        self.days, self.dt, self.steps_per_day = validator.time_parameters(self.days, self.dt)
        validator.population(
            self.N, {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0}
        )
        self.basic_reproduction_number = self.compute_r0(self.beta, self.r, self.gamma)

    @staticmethod
    def compute_r0(beta, r, gamma):
        """Basic reproduction number beta*r/gamma, safe for gamma = 0."""
        numerator = beta * r
        if gamma == 0:
            return math.inf if numerator > 0 else 0.0
        return numerator / gamma

    def run_simulation(self):
        """Integrate the model.

        Returns a dict with numpy arrays "S", "E", "I", "R", "time" (length
        days + 1) and the float "R0_basic".
        """
        self._validate()
        h = 1.0 / self.steps_per_day
        contact = self.beta * self.r
        eps = self.exposed_infectiousness
        s_now, e_now = float(self.S0), float(self.E0)
        i_now, r_now = float(self.I0), float(self.R0)
        size = self.days + 1
        s_hist, e_hist = np.empty(size), np.empty(size)
        i_hist, r_hist = np.empty(size), np.empty(size)
        s_hist[0], e_hist[0], i_hist[0], r_hist[0] = s_now, e_now, i_now, r_now
        for day in range(1, size):
            for _ in range(self.steps_per_day):
                new_exposed = min(contact * s_now * (i_now + eps * e_now) / self.N * h, s_now)
                exposed_to_inf = min(self.sigma * e_now * h, e_now + new_exposed)
                recoveries = min(self.gamma * i_now * h, i_now + exposed_to_inf)
                s_now -= new_exposed
                e_now += new_exposed - exposed_to_inf
                i_now += exposed_to_inf - recoveries
                r_now += recoveries
            s_hist[day], e_hist[day], i_hist[day], r_hist[day] = s_now, e_now, i_now, r_now
        return {
            "S": s_hist,
            "E": e_hist,
            "I": i_hist,
            "R": r_hist,
            "time": np.arange(size),
            "R0_basic": self.basic_reproduction_number,
        }
