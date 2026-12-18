"""SIR (Susceptible-Infectious-Recovered) model.

Equations: dS/dt = -beta*S*I/N, dI/dt = beta*S*I/N - gamma*I, dR/dt = gamma*I.
The basic reproduction number is R0 = beta/gamma as specified in the PRD.
"""

from models.base_model import EpidemicModel, infer_susceptible, merge_config
from parameter_validator import ParameterValidator


class SIRModel(EpidemicModel):
    """SIR model. The config key 'R0' is the initial number of recovered individuals."""

    DEFAULTS = {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    }

    def __init__(self, config=None):
        cfg = merge_config(self.DEFAULTS, config)
        infer_susceptible(cfg, ["I0", "R0"])
        ParameterValidator().validate_sir(cfg)   # raises ValueError on bad input
        super().__init__("SIR", cfg["days"], cfg["dt"])
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.initial_recovered = cfg["R0"]
        # gamma has been validated to be non-zero, so this division is safe.
        self.basic_reproduction_number = self.beta / self.gamma

    def _rhs(self, t, y):
        """Right-hand side of the SIR equations."""
        S, I, _ = y
        new_infections = self.beta * S * I / self.N
        return [-new_infections,
                new_infections - self.gamma * I,
                self.gamma * I]

    def run_simulation(self):
        """Return time points and the S, I, R arrays (one value per day)."""
        y = self.integrate(self._rhs, [self.S0, self.I0, self.initial_recovered])
        return {
            "time": self.time_points(),
            "S": y[:, 0].copy(),
            "I": y[:, 1].copy(),
            "R": y[:, 2].copy(),
            "R0_basic": self.basic_reproduction_number,
        }
