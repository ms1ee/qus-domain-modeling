"""SEIR (Susceptible-Exposed-Infectious-Recovered) model.

The model is advanced with a daily discrete-time update (one step per day,
explicit Euler), which mirrors the day-by-day formulation of the PRD:

    new_exposed  = beta * S * (I + eps * E) / N
    new_infected = sigma * E
    new_removed  = gamma * I

    S <- S - new_exposed
    E <- E + new_exposed - new_infected
    I <- I + new_infected - new_removed
    R <- R + new_removed

Each flow is capped by the number of individuals available in its source
compartment, so no compartment becomes negative. ``eps`` (config key
``latent_infectiousness``) controls transmission during the incubation
period; the default 0 gives the standard SEIR model.
"""

import numpy as np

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
    """Standard SEIR model advanced one day at a time."""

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

    def run_simulation(self):
        """Run the daily update for ``days`` days.

        Returns a dict with "time", "S", "E", "I", "R" arrays (days 0..days)
        and the scalar "R0_basic" (= beta / gamma).
        """
        n_days = self.days
        s_arr = np.zeros(n_days + 1)
        e_arr = np.zeros(n_days + 1)
        i_arr = np.zeros(n_days + 1)
        r_arr = np.zeros(n_days + 1)
        s_arr[0], e_arr[0], i_arr[0], r_arr[0] = (
            self.S0, self.E0, self.I0, self.R0)
        s_pop, e_pop, i_pop, r_pop = (float(self.S0), float(self.E0),
                                      float(self.I0), float(self.R0))
        for day in range(n_days):
            force = (self.beta * s_pop
                     * (i_pop + self.latent_infectiousness * e_pop) / self.N)
            new_exposed = min(force, s_pop)
            new_infected = min(self.sigma * e_pop, e_pop + new_exposed)
            new_removed = min(self.gamma * i_pop, i_pop + new_infected)
            s_pop -= new_exposed
            e_pop += new_exposed - new_infected
            i_pop += new_infected - new_removed
            r_pop += new_removed
            s_arr[day + 1] = s_pop
            e_arr[day + 1] = e_pop
            i_arr[day + 1] = i_pop
            r_arr[day + 1] = r_pop
        return {
            "time": np.arange(n_days + 1, dtype=float),
            "S": s_arr,
            "E": e_arr,
            "I": i_arr,
            "R": r_arr,
            "R0_basic": float(self.R0_basic),
        }
