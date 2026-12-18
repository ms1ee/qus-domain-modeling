"""Susceptible-Infectious-Recovered (SIR) model with parameter validation."""

from models.integrators import rk4_integrate
from validation import (fill_susceptible, is_real_number, raise_if_invalid,
                        validate_params)


class SIRModel:
    """SIR model integrated with fourth-order Runge-Kutta.

    Config keys: N, beta, gamma, S0, I0, R0 (initial recovered count), days, dt.
    The basic reproduction number is R0 = beta / gamma (stored as
    ``basic_reproduction_number``).
    """

    DEFAULT_CONFIG = {
        "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1,
        "R0": 0, "days": 100, "dt": 1.0,
    }

    def __init__(self, config=None):
        user_cfg = dict(config or {})
        cfg = dict(self.DEFAULT_CONFIG)
        cfg.update(user_cfg)
        fill_susceptible(cfg, user_cfg, other_keys=("I0", "R0"))
        errors = validate_params("SIR", cfg, nonneg_keys=("beta", "gamma"),
                                 init_keys=("S0", "I0", "R0"))
        gamma = cfg.get("gamma")
        if is_real_number(gamma) and gamma == 0:
            errors.append("[SIR] division by zero: gamma = 0 makes the basic reproduction "
                          "number R0 = beta/gamma undefined; use a positive recovery rate")
        raise_if_invalid("SIR", errors)

        self.config = cfg
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.initial_recovered = float(cfg["R0"])
        self.days = int(round(cfg["days"]))
        self.dt = float(cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma
        self.results = None

    def _derivatives(self, y):
        """Right-hand side of the SIR equations."""
        s_val, i_val, _ = y
        infection = self.beta * s_val * i_val / self.N
        recovery = self.gamma * i_val
        return [-infection, infection - recovery, recovery]

    def run_simulation(self):
        """Run the simulation; returns {"S", "I", "R"} arrays with days+1 values."""
        y0 = [self.S0, self.I0, self.initial_recovered]
        traj = rk4_integrate(self._derivatives, y0, self.days, self.dt)
        self.results = {
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
        return self.results
