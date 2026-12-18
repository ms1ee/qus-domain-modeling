"""SI (Susceptible-Infectious) model with a contact rate.

Force of infection: lambda = beta * r * S * I / N.
"""

from models.base_model import EpidemicModel, infer_susceptible, merge_config
from parameter_validator import ParameterValidator


class SIModel(EpidemicModel):
    """Susceptible-Infectious model simulated for a fixed number of days."""

    DEFAULTS = {
        "N": 10000, "beta": 0.01, "r": 10.0, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    }

    def __init__(self, config=None):
        cfg = merge_config(self.DEFAULTS, config)
        infer_susceptible(cfg, ["I0"])
        ParameterValidator().validate_si(cfg)
        super().__init__("SI", cfg["days"], cfg["dt"])
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]

    def _rhs(self, t, y):
        """Right-hand side of the SI equations."""
        S, I = y
        new_infections = self.beta * self.r * S * I / self.N
        return [-new_infections, new_infections]

    def run_simulation(self):
        """Return time points and the S and I arrays (one value per day)."""
        y = self.integrate(self._rhs, [self.S0, self.I0])
        return {
            "time": self.time_points(),
            "S": y[:, 0].copy(),
            "I": y[:, 1].copy(),
        }
