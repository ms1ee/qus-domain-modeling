"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model."""
import numpy as np

from models import validation
from models.integrator import rk4_integrate

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20.0,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 1.0,
    "latent_infectivity": 0.0,
}


class SEIRModel:
    """SEIR model with contact rate r.

    New infections: lambda = beta*r*(I + eps*E)*S/N, where eps is the
    infectiousness of exposed individuals during the incubation period
    (latent_infectivity; 0 means exposed individuals are not infectious).

    dS = -lambda, dE = lambda - sigma*E, dI = sigma*E - gamma*I, dR = gamma*I
    Basic reproduction number: R0 = beta*r/gamma.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.sigma = cfg["sigma"]
        self.gamma = cfg["gamma"]
        self.r = cfg["r"]
        self.E0 = cfg["E0"]
        self.I0 = cfg["I0"]
        self.R0_initial = cfg["R0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self.latent_infectivity = cfg["latent_infectivity"]
        self.S0 = validation.resolve_susceptible(self.N, cfg["S0"], self.E0, self.I0,
                                                 self.R0_initial)
        self.result = None
        self._validate()
        self.days = int(self.days)

    def _validate(self):
        """Raise ValueError describing every invalid parameter."""
        errors = []
        validation.check_nonnegative(errors, "beta", self.beta)
        validation.check_nonnegative(errors, "sigma", self.sigma)
        validation.check_nonnegative(errors, "r", self.r)
        validation.check_nonnegative(errors, "latent_infectivity", self.latent_infectivity)
        if validation.is_valid_number(self.latent_infectivity) and self.latent_infectivity > 1:
            errors.append(f"latent_infectivity must lie in [0, 1], got {self.latent_infectivity}")
        if validation.is_valid_number(self.gamma) and self.gamma == 0:
            errors.append("gamma must be greater than 0: gamma = 0 makes R0 = beta*r/gamma "
                          "undefined (division by zero)")
        else:
            validation.check_positive(errors, "gamma", self.gamma)
        validation.check_time_parameters(errors, self.days, self.dt)
        validation.check_population(errors, self.N, {
            "S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0_initial})
        validation.raise_if_errors(errors)

    @property
    def R0_basic(self):
        """Basic reproduction number beta*r/gamma."""
        return float(self.beta) * float(self.r) / float(self.gamma)

    def run_simulation(self):
        """Run the simulation.

        Returns dict with "time", "S", "E", "I", "R" arrays and "R0_basic".
        """
        N = float(self.N)
        k = float(self.beta) * float(self.r)
        sigma = float(self.sigma)
        gamma = float(self.gamma)
        eps = float(self.latent_infectivity)

        def rhs(y):
            S, E, I, _ = y
            new_inf = k * (I + eps * E) * S / N
            return np.array([-new_inf,
                             new_inf - sigma * E,
                             sigma * E - gamma * I,
                             gamma * I])

        traj = rk4_integrate(rhs, [self.S0, self.E0, self.I0, self.R0_initial],
                             self.days, self.dt)
        self.result = {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "R0_basic": self.R0_basic,
        }
        return self.result
