"""SEIR (Susceptible-Exposed-Infectious-Recovered) model.

Force of infection: lambda = beta * r * S * (I [+ E]) / N, where the term E is
included only when `latent_infectiousness` is True (exposed individuals can
transmit during the incubation period).
"""

from models.base_model import EpidemicModel, infer_susceptible, merge_config
from parameter_validator import ParameterValidator


class SEIRModel(EpidemicModel):
    """SEIR model with optional infectiousness during the latent period."""

    DEFAULTS = {
        "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20.0,
        "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0,
        "latent_infectiousness": False,
    }

    def __init__(self, config=None):
        cfg = merge_config(self.DEFAULTS, config)
        infer_susceptible(cfg, ["E0", "I0", "R0"])
        ParameterValidator().validate_seir(cfg)
        super().__init__("SEIR", cfg["days"], cfg["dt"])
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.sigma = float(cfg["sigma"])
        self.gamma = float(cfg["gamma"])
        self.r = float(cfg["r"])
        self.S0 = cfg["S0"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.initial_recovered = cfg["R0"]
        self.latent_infectiousness = bool(cfg["latent_infectiousness"])
        # gamma is validated to be non-zero.
        self.basic_reproduction_number = self.beta * self.r / self.gamma

    def _rhs(self, t, y):
        """Right-hand side of the SEIR equations."""
        S, E, I, _ = y
        infectious_pool = I + E if self.latent_infectiousness else I
        force = self.beta * self.r * S * infectious_pool / self.N
        return [-force,
                force - self.sigma * E,
                self.sigma * E - self.gamma * I,
                self.gamma * I]

    def run_simulation(self):
        """Return time points and the S, E, I, R arrays plus the basic reproduction number."""
        y = self.integrate(self._rhs, [self.S0, self.E0, self.I0, self.initial_recovered])
        return {
            "time": self.time_points(),
            "S": y[:, 0].copy(),
            "E": y[:, 1].copy(),
            "I": y[:, 2].copy(),
            "R": y[:, 3].copy(),
            "R0_basic": self.basic_reproduction_number,
        }
