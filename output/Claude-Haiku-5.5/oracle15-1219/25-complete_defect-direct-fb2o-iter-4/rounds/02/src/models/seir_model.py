"""SEIR (Susceptible-Exposed-Infectious-Recovered) model.

Mass-action transmission with the PRD's transmission rate beta:

    dS/dt = -beta * S * (I + eps * E)
    dE/dt =  beta * S * (I + eps * E) - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``eps`` (config key ``latent_infectiousness``) controls transmission during
the incubation period; the default 0 gives the standard SEIR model. The
system is stiff at the start of an outbreak, so it is integrated with the
LSODA solver from scipy and sampled once per day.
"""

import numpy as np
from scipy.integrate import solve_ivp

from models.base import merge_config
from validation import (check_days, check_nonnegative, check_population,
                        check_positive)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "S0": None,
    "days": 160,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """Standard SEIR model with mass-action transmission."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        self.latent_infectiousness = check_nonnegative(
            "latent_infectiousness", cfg["latent_infectiousness"])
        if cfg.get("S0") is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = check_nonnegative("S0", cfg["S0"])
        check_population(self.N, {"S0": self.S0, "E0": self.E0,
                                  "I0": self.I0, "R0": self.R0})
        self.days = check_days(cfg["days"])
        self.R0_basic = self.beta / self.gamma

    def _derivatives(self, t, y):
        """Right-hand side of the SEIR ODE system."""
        s_pop, e_pop, i_pop, _ = y
        force = self.beta * s_pop * (i_pop
                                     + self.latent_infectiousness * e_pop)
        return np.array([-force,
                         force - self.sigma * e_pop,
                         self.sigma * e_pop - self.gamma * i_pop,
                         self.gamma * i_pop])

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with "time", "S", "E", "I", "R" arrays (days 0..days)
        and the scalar "R0_basic" (= beta / gamma).
        """
        t_eval = np.arange(self.days + 1, dtype=float)
        y0 = [float(self.S0), float(self.E0), float(self.I0), float(self.R0)]
        sol = solve_ivp(self._derivatives, (0.0, float(self.days)), y0,
                        method="LSODA", t_eval=t_eval,
                        rtol=1e-8, atol=1e-8)
        if not sol.success or sol.y.shape[1] != self.days + 1:
            raise RuntimeError(f"SEIR integration failed: {sol.message}")
        states = np.maximum(sol.y, 0.0)
        return {
            "time": t_eval,
            "S": states[0].copy(),
            "E": states[1].copy(),
            "I": states[2].copy(),
            "R": states[3].copy(),
            "R0_basic": float(self.R0_basic),
        }
