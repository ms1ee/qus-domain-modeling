"""Classic SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model.

    dS/dt = -beta * r * (I + eps * E) * S / N
    dE/dt =  beta * r * (I + eps * E) * S / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

``beta`` is the transmission probability per contact, ``r`` the contact rate
(as in the SI model), and ``eps`` (config key ``latent_infectiousness``) the
relative infectiousness during the incubation (exposed) period; 0 means
exposed people do not transmit.
"""

import numpy as np

from models._utils import (
    check_compartment_sum,
    check_days,
    check_positive,
    integrate_rk4,
    steps_per_day,
)


class SEIRModel:
    """SEIR model integrated with a fixed-step fourth-order Runge-Kutta scheme."""

    DEFAULTS = {
        "N": 10000,
        "beta": 0.03,
        "contact_rate": 10.0,
        "sigma": 0.1,
        "gamma": 0.1,
        "S0": 9999.0,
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
        self.contact_rate = check_positive("contact_rate", cfg["contact_rate"],
                                           allow_zero=True)
        self.sigma = check_positive("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.S0 = check_positive("S0", cfg["S0"], allow_zero=True)
        self.E0 = check_positive("E0", cfg["E0"], allow_zero=True)
        self.I0 = check_positive("I0", cfg["I0"], allow_zero=True)
        self.R0 = check_positive("R0", cfg["R0"], allow_zero=True)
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

    def _derivative(self, y):
        """Return the time derivative of the state vector ``y = [S, E, I, R]``."""
        s, e, i, _ = y
        force = (self.beta * self.contact_rate
                 * (i + self.latent_infectiousness * e) * s / self.N)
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
        trajectory = integrate_rk4(
            self._derivative,
            [self.S0, self.E0, self.I0, self.R0],
            self.days,
            self.dt,
        )
        return {
            "S": trajectory[:, 0].copy(),
            "E": trajectory[:, 1].copy(),
            "I": trajectory[:, 2].copy(),
            "R": trajectory[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number()),
        }
