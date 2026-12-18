"""Susceptible-Infectious-Recovered (SIR) epidemic model with parameter validation."""
import numpy as np

from models import validation
from models.integrator import rk4_integrate

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model: dS = -beta*S*I/N, dI = beta*S*I/N - gamma*I, dR = gamma*I.

    The constructor argument ``R0`` in the config is the initial number of
    recovered individuals. The basic reproduction number beta/gamma is stored
    in ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.gamma = cfg["gamma"]
        self.I0 = cfg["I0"]
        self.R0_initial = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.S0 = validation.resolve_susceptible(self.N, cfg["S0"], self.I0, self.R0_initial)
        self.basic_reproduction_number = None
        self.result = None
        self._validate()
        self.days = int(self.days)
        self.basic_reproduction_number = float(self.beta) / float(self.gamma)

    def _validate(self):
        """Detect parameter anomalies and raise ValueError with specific messages."""
        errors = []
        validation.check_nonnegative(errors, "beta", self.beta)
        if validation.is_valid_number(self.gamma) and self.gamma == 0:
            errors.append("gamma must be greater than 0: gamma = 0 makes the basic "
                          "reproduction number R0 = beta/gamma undefined (division by zero)")
        else:
            validation.check_positive(errors, "gamma", self.gamma)
        validation.check_time_parameters(errors, self.days, self.dt)
        validation.check_population(errors, self.N, {
            "S0": self.S0, "I0": self.I0, "R0": self.R0_initial})
        validation.raise_if_errors(errors)

    def run_simulation(self):
        """Run the simulation and return {"time", "S", "I", "R"} arrays."""
        N = float(self.N)
        beta = float(self.beta)
        gamma = float(self.gamma)

        def rhs(y):
            S, I, _ = y
            new_inf = beta * S * I / N
            return np.array([-new_inf, new_inf - gamma * I, gamma * I])

        traj = rk4_integrate(rhs, [self.S0, self.I0, self.R0_initial], self.days, self.dt)
        self.result = {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0],
            "I": traj[:, 1],
            "R": traj[:, 2],
        }
        return self.result
