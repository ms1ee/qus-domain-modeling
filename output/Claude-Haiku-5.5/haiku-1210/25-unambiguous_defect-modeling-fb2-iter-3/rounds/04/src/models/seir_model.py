"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model.

The incidence is ``beta * r * S * (I + epsilon * E) / N``. ``epsilon`` is the
relative infectiousness of exposed (latent) individuals; it is 0 in the
standard model and is used by the latent-period comparison.
"""

import numpy as np

from .base import (
    check_compartments,
    check_days,
    check_non_negative,
    check_positive,
    check_time_step,
    merge_config,
    rk4_integrate,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "epsilon": 0.0,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 0.1,
}


class SEIRModel:
    """SEIR model.

    Config keys: N, beta, sigma, gamma, r, epsilon, S0, E0, I0, R0, days,
    dt. ``config=None`` gives the PRD parameters with N=10000, S0=N-1,
    E0=0, I0=1, R0=0. ``R0`` in the config is the initial recovered count.
    """

    model_type = "SEIR"

    def __init__(self, config=None):
        user_cfg = merge_config({}, config)
        cfg = merge_config(DEFAULT_CONFIG, user_cfg)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.r = check_non_negative("r", cfg["r"])
        self.epsilon = check_non_negative("epsilon", cfg["epsilon"])
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        self.S0 = check_non_negative(
            "S0", user_cfg.get("S0", self.N - self.E0 - self.I0 - self.R0)
        )
        check_compartments(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0},
        )
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        # Next-generation basic reproduction number with infectious exposed
        # individuals; reduces to beta*r/gamma when epsilon = 0.
        self.basic_reproduction_number = self.beta * self.r * (
            self.epsilon / self.sigma + 1.0 / self.gamma
        )

    def _derivative(self, y):
        """Right-hand side of the SEIR system for ``y = [S, E, I, R]``."""
        s_val, e_val, i_val, _ = y
        force = self.beta * self.r * s_val * (i_val + self.epsilon * e_val)
        force /= self.N
        progression = self.sigma * e_val
        recovery = self.gamma * i_val
        return np.array([-force, force - progression, progression - recovery,
                         recovery])

    def run_simulation(self):
        """Integrate the model.

        Returns
        -------
        dict
            ``"S"``, ``"E"``, ``"I"``, ``"R"``, ``"time"``: numpy arrays with
            one value per day; ``"R0_basic"``: float basic reproduction
            number.
        """
        arr = rk4_integrate(
            self._derivative,
            [self.S0, self.E0, self.I0, self.R0],
            self.days,
            self.dt,
        )
        return {
            "S": arr[:, 0].copy(),
            "E": arr[:, 1].copy(),
            "I": arr[:, 2].copy(),
            "R": arr[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
