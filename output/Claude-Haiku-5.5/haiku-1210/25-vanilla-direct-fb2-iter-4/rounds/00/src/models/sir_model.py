"""Susceptible-Infectious-Recovered (SIR) model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

Basic reproduction number: R0 = beta / gamma.
"""

import numpy as np

from numerics import simulate_daily
from validation import (
    check_nonnegative,
    check_population,
    check_range,
    check_timing,
    is_real,
    raise_if_errors,
)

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

BETA_MAX = 100.0  # plausibility bound for a per-day transmission rate


def validate_sir_config(cfg):
    """Return a list of human-readable parameter errors (empty if valid)."""
    errors = check_population(
        cfg["N"], {"S0": cfg["S0"], "I0": cfg["I0"], "R0": cfg["R0"]}
    )

    beta_errors = check_nonnegative("beta", cfg["beta"])
    errors += beta_errors or check_range("beta", cfg["beta"], 0.0, BETA_MAX)

    gamma = cfg["gamma"]
    if not is_real(gamma):
        errors.append(f"non-numeric value for gamma: {gamma!r}")
    elif gamma == 0:
        errors.append(
            "gamma=0 causes division by zero in R0 = beta/gamma; gamma must be > 0"
        )
    elif gamma < 0:
        errors.append(f"negative value for gamma: {gamma} (must be > 0)")

    errors += check_timing(cfg["days"], cfg["dt"])
    return errors


class SIRModel:
    """SIR epidemic model integrated with an RK4 scheme."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        # Derive the initial susceptible count when it is not supplied.
        if cfg["S0"] is None and all(
            is_real(cfg[k]) for k in ("N", "I0", "R0")
        ):
            cfg["S0"] = cfg["N"] - cfg["I0"] - cfg["R0"]
        raise_if_errors(validate_sir_config(cfg), "SIR")
        self.N = float(cfg["N"])
        self.beta = float(cfg["beta"])
        self.gamma = float(cfg["gamma"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.R0 = float(cfg["R0"])  # initial recovered count
        self.days = int(round(cfg["days"]))
        self.dt = float(cfg["dt"])

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def _rhs(self, y):
        """Right-hand side of the SIR equations."""
        S, I, _R = y
        new_infections = self.beta * S * I / self.N
        recoveries = self.gamma * I
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation.

        Returns
        -------
        dict
            "time", "S", "I", "R": arrays with one value per day from 0 to days.
        """
        daily = simulate_daily(
            self._rhs, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "time": np.arange(self.days + 1),
            "S": daily[:, 0].copy(),
            "I": daily[:, 1].copy(),
            "R": daily[:, 2].copy(),
        }
