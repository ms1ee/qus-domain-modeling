"""Classic SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model.

Mass-action transmission on population counts, integrated with scipy's
adaptive ODE solver and sampled once per day:

    dS/dt = -beta * S * (I + eps * E)
    dE/dt =  beta * S * (I + eps * E) - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``eps`` (config key ``latent_infectiousness``) is the relative infectiousness
during the incubation (exposed) period; 0 means exposed people do not transmit.
"""

import numpy as np
from scipy.integrate import odeint

from models._utils import check_compartment_sum, check_days, check_positive, steps_per_day


class SEIRModel:
    """SEIR model solved with scipy.integrate.odeint, one output value per day."""

    DEFAULTS = {
        "N": 10000,
        "beta": 0.03,
        "sigma": 0.1,
        "gamma": 0.1,
        "S0": None,
        "E0": 0.0,
        "I0": 1.0,
        "R0": 0.0,
        "days": 160,
        "dt": 0.1,
        "latent_infectiousness": 0.0,
    }

    def __init__(self, config=None):
        cfg = dict(self.DEFAULTS)
        cfg.update(config or {})
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_positive("beta", cfg["beta"], allow_zero=True)
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.E0 = check_positive("E0", cfg["E0"], allow_zero=True)
        self.I0 = check_positive("I0", cfg["I0"], allow_zero=True)
        self.R0 = check_positive("R0", cfg["R0"], allow_zero=True)
        if cfg["S0"] is None:
            # Default: everyone not in E, I or R is susceptible (S0 = N - 1 for the PRD values).
            self.S0 = self.N - self.E0 - self.I0 - self.R0
            if self.S0 < 0:
                raise ValueError("E0 + I0 + R0 exceeds the total population N")
        else:
            self.S0 = check_positive("S0", cfg["S0"], allow_zero=True)
        self.latent_infectiousness = check_positive(
            "latent_infectiousness", cfg["latent_infectiousness"], allow_zero=True
        )
        check_compartment_sum(self.N, [self.S0, self.E0, self.I0, self.R0],
                              "S0 + E0 + I0 + R0")
        self.days = check_days(cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        steps_per_day(self.dt)

    def basic_reproduction_number(self):
        """Return the basic reproduction number beta / gamma (PRD formula)."""
        return self.beta / self.gamma

    def _derivative(self, y, _t):
        """Return the time derivative of the state vector ``y = [S, E, I, R]``."""
        s, e, i, _ = y
        force = self.beta * s * (i + self.latent_infectiousness * e)
        return np.array([
            -force,
            force - self.sigma * e,
            self.sigma * e - self.gamma * i,
            self.gamma * i,
        ])

    def run_simulation(self):
        """Simulate the model.

        Returns:
            dict with numpy arrays "S", "E", "I", "R" (one value per day, day 0
            to ``days`` inclusive), "time" (day indices) and "R0_basic" (float).
        """
        t = np.arange(self.days + 1, dtype=float)
        y0 = np.array([self.S0, self.E0, self.I0, self.R0], dtype=float)
        solution = odeint(self._derivative, y0, t, hmax=float(self.dt))
        solution = np.maximum(solution, 0.0)
        return {
            "S": solution[:, 0].copy(),
            "E": solution[:, 1].copy(),
            "I": solution[:, 2].copy(),
            "R": solution[:, 3].copy(),
            "time": t,
            "R0_basic": float(self.basic_reproduction_number()),
        }
