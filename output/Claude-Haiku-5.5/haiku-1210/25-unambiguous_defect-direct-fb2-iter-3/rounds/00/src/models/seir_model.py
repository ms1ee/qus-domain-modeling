"""Susceptible-Exposed-Infectious-Recovered (SEIR) epidemic model.

Equations (lambda = beta * r * (I + eps * E) / N, where eps is the
"latent_infectiousness": the relative infectiousness of exposed individuals):
    dS/dt = -lambda * S
    dE/dt =  lambda * S - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta * r / gamma.
"""

import numpy as np

from models.common import (
    check_days,
    check_dt,
    check_nonnegative,
    check_population_split,
    check_positive,
    rk4_integrate,
    to_float,
)

PRD_DEFAULTS = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "r": 20,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 180,
    "dt": 1.0,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model with contact rate r and transmission rate beta.

    If config is None the PRD parameters are used (N=10000, S0=N-1, E0=0,
    I0=1, R0=0). When S0 is omitted it is computed as N - E0 - I0 - R0.
    """

    def __init__(self, config=None):
        user = dict(config or {})
        cfg = dict(PRD_DEFAULTS)
        cfg.update(user)

        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.r = check_nonnegative("r", cfg["r"])
        gamma = to_float("recovery rate gamma", cfg["gamma"])
        if gamma <= 0:
            raise ValueError(
                f"recovery rate gamma must be positive, got {cfg['gamma']!r}"
            )
        self.gamma = gamma
        self.latent_infectiousness = check_nonnegative(
            "latent_infectiousness", cfg["latent_infectiousness"]
        )
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R_init = check_nonnegative("R0", cfg["R0"])
        s0 = user.get("S0")
        self.S0 = (
            (self.N - self.E0 - self.I0 - self.R_init)
            if s0 is None
            else check_nonnegative("S0", s0)
        )
        check_population_split(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R_init},
        )
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

    @property
    def R0_basic(self):
        """Basic reproduction number R0 = beta * r / gamma."""
        return self.beta * self.r / self.gamma

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with "S", "E", "I", "R", "time" numpy arrays and
            "R0_basic" (float).
        """
        k = self.beta * self.r
        eps = self.latent_infectiousness
        sigma, gamma, n_pop = self.sigma, self.gamma, self.N

        def rhs(y):
            s, e, i, _ = y
            infection = k * s * (i + eps * e) / n_pop
            return np.array(
                [
                    -infection,
                    infection - sigma * e,
                    sigma * e - gamma * i,
                    gamma * i,
                ]
            )

        states = rk4_integrate(
            rhs,
            [self.S0, self.E0, self.I0, self.R_init],
            self.days,
            self.dt,
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": states[:, 0].copy(),
            "E": states[:, 1].copy(),
            "I": states[:, 2].copy(),
            "R": states[:, 3].copy(),
            "R0_basic": float(self.R0_basic),
        }
