"""Susceptible-Infectious (SI) model."""

from models.integrators import rk4_integrate
from validation import fill_susceptible, raise_if_invalid, validate_params


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N.

    Config keys: N, beta, r, S0, I0, days, dt.
    """

    DEFAULT_CONFIG = {
        "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1,
        "days": 200, "dt": 1.0,
    }

    def __init__(self, config=None):
        user_cfg = dict(config or {})
        cfg = dict(self.DEFAULT_CONFIG)
        cfg.update(user_cfg)
        fill_susceptible(cfg, user_cfg, other_keys=("I0",))
        errors = validate_params("SI", cfg, nonneg_keys=("beta", "r"),
                                 init_keys=("S0", "I0"))
        raise_if_invalid("SI", errors)
        self.config = cfg
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.days = int(round(cfg["days"]))
        self.dt = float(cfg["dt"])
        self.results = None

    def _derivatives(self, y):
        """Right-hand side of the SI equations."""
        s_val, i_val = y
        infection = self.beta * self.r * s_val * i_val / self.N
        return [-infection, infection]

    def run_simulation(self):
        """Run the simulation; returns {"S": array, "I": array} with days+1 values."""
        traj = rk4_integrate(self._derivatives, [self.S0, self.I0], self.days, self.dt)
        self.results = {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
        return self.results
