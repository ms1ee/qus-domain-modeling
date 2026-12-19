"""Standard SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model.

Force of infection: beta * contact_rate * (I + f * E) * S / N, where f is the
relative infectiousness of exposed (latent) individuals. f = 0 reproduces the
classic SEIR model; f > 0 is used for the latent-period infectiousness study.
"""

import numpy as np

from .common import clip_non_negative, default_susceptible, integrate_ode
from .validation import ParameterValidator, reproduction_number

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "contact_rate": 20.0,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "include_latent_infectiousness": False,
    "latent_infectiousness": 0.5,
}


class SEIRModel:
    """Susceptible-Exposed-Infectious-Recovered model."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.sigma = cfg["sigma"]
        self.gamma = cfg["gamma"]
        self.contact_rate = cfg["contact_rate"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.initial_recovered = cfg["R0"]
        if cfg["S0"] is None:
            self.S0 = default_susceptible(self.N, self.E0, self.I0, self.initial_recovered)
        else:
            self.S0 = cfg["S0"]
        self.simulation_days = cfg["days"]
        self.dt = cfg["dt"]
        self.include_latent_infectiousness = cfg["include_latent_infectiousness"]
        self.latent_infectiousness = cfg["latent_infectiousness"]
        self.R0_basic = float("nan")
        self.time = None
        self._validate()

    def _validate(self):
        """Raise ValueError if any parameter is invalid."""
        validator = ParameterValidator("SEIR")
        validator.check_population(self.N)
        for name in ("beta", "sigma", "gamma", "contact_rate"):
            validator.check_non_negative(name, getattr(self, name))
        validator.check_range("latent_infectiousness", self.latent_infectiousness, 0.0, 1.0)
        validator.check_bool("include_latent_infectiousness",
                             self.include_latent_infectiousness)
        validator.check_initial_conditions(
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.initial_recovered},
            self.N)
        validator.check_time(self.simulation_days, self.dt)
        validator.raise_if_invalid()
        self.R0_basic = reproduction_number(float(self.beta) * float(self.contact_rate),
                                            float(self.gamma))

    def run_simulation(self):
        """Integrate the SEIR model.

        Returns:
            dict with numpy arrays "S", "E", "I", "R", "time" (one value per day),
            and "R0_basic" (float, beta * contact_rate / gamma).
        """
        self._validate()
        N = float(self.N)
        beta = float(self.beta)
        sigma = float(self.sigma)
        gamma = float(self.gamma)
        contact = float(self.contact_rate)
        f = float(self.latent_infectiousness) if self.include_latent_infectiousness else 0.0

        def rhs(_t, y):
            S, E, I, _R = y
            force = beta * contact * (I + f * E) * S / N
            return [-force, force - sigma * E, sigma * E - gamma * I, gamma * I]

        days = int(self.simulation_days)
        y0 = [float(self.S0), float(self.E0), float(self.I0), float(self.initial_recovered)]
        traj = clip_non_negative(integrate_ode(rhs, y0, days, self.dt))
        self.time = np.arange(days + 1, dtype=float)
        return {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": self.time.copy(),
            "R0_basic": float(self.R0_basic),
        }
