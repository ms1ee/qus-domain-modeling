"""SIR (Susceptible-Infectious-Recovered) epidemic model.

Equations: dS/dt = -beta*S*I/N, dI/dt = beta*S*I/N - gamma*I, dR/dt = gamma*I.
Basic reproduction number: R0 = beta / gamma.
"""

import numpy as np

from models.base import ValidationCollector, raise_for_issues, rk4_integrate

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,      # None -> derived as N - I0 - R0
    "I0": 1,
    "R0": 0,         # initial number of recovered individuals
    "days": 100,
    "dt": 0.1,
}


def resolve_sir_config(config=None):
    """Merge a user configuration with defaults and derive S0 when absent."""
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(config or {})
    if cfg["S0"] is None and all(_is_num(cfg[k]) for k in ("N", "I0", "R0")):
        cfg["S0"] = cfg["N"] - cfg["I0"] - cfg["R0"]
    return cfg


def _is_num(value):
    from models.base import is_number
    return is_number(value)


def validate_sir_config(cfg):
    """Detect parameter anomalies (negative values, out-of-range, abnormal
    initial conditions, incorrect time settings, abnormal population, and
    division-by-zero edge cases). Returns a list of ValidationIssue."""
    v = ValidationCollector()
    v.check_population(cfg["N"])
    v.check_non_negative("beta", cfg["beta"])
    gamma_ok = v.check_non_negative("gamma", cfg["gamma"])
    if gamma_ok and cfg["gamma"] == 0:
        v.add("gamma", ValidationCollector.DIVISION,
              "gamma=0 makes R0 = beta/gamma divide by zero; gamma must be > 0")
    elif gamma_ok:
        v.check_in_range("gamma", cfg["gamma"], 0.0, 1.0)
    if cfg["S0"] is None:
        v.add("S0", ValidationCollector.INITIAL,
              "S0 is missing and cannot be derived from N, I0 and R0")
    else:
        v.check_compartments(cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"],
                                        "R0": cfg["R0"]})
    v.check_time(cfg["days"], cfg["dt"])
    return v.issues


class SIRModel:
    """Deterministic SIR model integrated with RK4."""

    def __init__(self, config=None):
        cfg = resolve_sir_config(config)
        raise_for_issues(validate_sir_config(cfg), "SIR")
        self.N = cfg["N"]
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.initial_recovered = float(cfg["R0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta / gamma (gamma > 0 is validated)."""
        return self.beta / self.gamma

    def validate_parameters(self):
        """Return the anomalies of the current parameters (empty list if valid)."""
        cfg = {"N": self.N, "beta": self.beta, "gamma": self.gamma, "S0": self.S0,
               "I0": self.I0, "R0": self.initial_recovered, "days": self.days,
               "dt": self.dt}
        return validate_sir_config(cfg)

    def run_simulation(self):
        """Run the simulation.

        Returns:
            dict with numpy arrays "S", "I", "R", and "time" (day index).
        """
        population = float(self.N)
        beta, gamma = self.beta, self.gamma

        def deriv(_t, y):
            S, I, _R = y
            infection = beta * S * I / population
            return np.array([-infection, infection - gamma * I, gamma * I])

        traj = rk4_integrate(deriv, [self.S0, self.I0, self.initial_recovered],
                             self.days, self.dt)
        return {
            "S": traj[:, 0],
            "I": traj[:, 1],
            "R": traj[:, 2],
            "time": np.arange(self.days + 1),
        }
