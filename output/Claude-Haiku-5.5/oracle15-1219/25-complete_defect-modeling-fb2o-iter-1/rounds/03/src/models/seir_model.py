"""Classic SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model.

Discrete daily update (forward Euler with step ``dt`` days, default 1 day):

    new_inf = beta * (I + eps * E) * S / N
    S <- S - new_inf
    E <- E + new_inf - sigma * E
    I <- I + sigma * E - gamma * I
    R <- R + gamma * I

``eps`` (config key ``latent_infectiousness``) is the relative infectiousness
during the incubation (exposed) period; 0 means exposed people do not transmit.
"""

import numpy as np

from models._utils import check_compartment_sum, check_days, check_positive, steps_per_day


class SEIRModel:
    """SEIR model advanced with a forward-Euler time stepping scheme."""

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
        "dt": 1.0,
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
        self.steps = steps_per_day(self.dt)

    def basic_reproduction_number(self):
        """Return the basic reproduction number beta / gamma (PRD formula)."""
        return self.beta / self.gamma

    def run_simulation(self):
        """Simulate the model.

        Returns:
            dict with numpy arrays "S", "E", "I", "R" (one value per day, day 0
            to ``days`` inclusive), "time" (day indices) and "R0_basic" (float).
        """
        n_days = self.days
        out = np.empty((n_days + 1, 4))
        s, e, i, r = self.S0, self.E0, self.I0, self.R0
        out[0] = [s, e, i, r]
        h = float(self.dt)
        for day in range(1, n_days + 1):
            for _ in range(self.steps):
                new_inf = self.beta * (i + self.latent_infectiousness * e) * s / self.N
                to_i = self.sigma * e
                to_r = self.gamma * i
                s = max(s - h * new_inf, 0.0)
                e = max(e + h * (new_inf - to_i), 0.0)
                i = max(i + h * (to_i - to_r), 0.0)
                r = r + h * to_r
            out[day] = [s, e, i, r]
        return {
            "S": out[:, 0].copy(),
            "E": out[:, 1].copy(),
            "I": out[:, 2].copy(),
            "R": out[:, 3].copy(),
            "time": np.arange(n_days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number()),
        }
