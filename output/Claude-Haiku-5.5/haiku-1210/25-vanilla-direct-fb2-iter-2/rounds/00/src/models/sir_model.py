"""SIR (Susceptible-Infectious-Recovered) epidemic model with parameter validation."""
import numpy as np

from config import SIR_DEFAULTS
from models.common import (check_time_parameters, initial_sum_issue, integrate_rk4,
                           is_finite_number, merge_config)

MAX_RATE = 10.0  # plausible upper bound for per-day rates


class SIRModel:
    """Deterministic SIR model.

    dS/dt = -beta*S*I/N,  dI/dt = beta*S*I/N - gamma*I,  dR/dt = gamma*I
    The config key "R0" is the initial number of recovered individuals;
    the basic reproduction number is stored in basic_reproduction_number.
    """

    def __init__(self, config=None):
        self.config = merge_config(SIR_DEFAULTS, config)
        issues = self.check_parameters(self.config)
        if issues:
            raise ValueError("Invalid SIR parameters: " + "; ".join(issues))
        c = self.config
        self.N = float(c["N"])
        self.beta = float(c["beta"])
        self.gamma = float(c["gamma"])
        self.S0 = float(c["S0"])
        self.I0 = float(c["I0"])
        self.R0 = float(c["R0"])
        self.days, _ = check_time_parameters(c["days"], c["dt"])
        self.dt = float(c["dt"])
        self.basic_reproduction_number = self.beta / self.gamma

    @staticmethod
    def check_parameters(config):
        """Return a list of human-readable parameter problems (empty if valid)."""
        issues = []
        N = config.get("N")
        if not is_finite_number(N) or N <= 0:
            issues.append(f"abnormal population value: N must be a positive finite number, "
                          f"got {N!r}")

        beta = config.get("beta")
        if not is_finite_number(beta):
            issues.append(f"invalid transmission rate: beta must be a finite number, got {beta!r}")
        elif beta < 0:
            issues.append(f"negative transmission rate: beta={beta} must be >= 0")
        elif beta > MAX_RATE:
            issues.append(f"out-of-range transmission rate: beta={beta} exceeds {MAX_RATE}")

        gamma = config.get("gamma")
        if not is_finite_number(gamma):
            issues.append(f"invalid recovery rate: gamma must be a finite number, got {gamma!r}")
        elif gamma < 0:
            issues.append(f"negative recovery rate: gamma={gamma} must be > 0")
        elif gamma == 0:
            issues.append("zero recovery rate: gamma=0 makes R0 = beta/gamma undefined "
                          "(division by zero); gamma must be > 0")
        elif gamma > MAX_RATE:
            issues.append(f"out-of-range recovery rate: gamma={gamma} exceeds {MAX_RATE}")

        init = {}
        for key in ("S0", "I0", "R0"):
            value = config.get(key)
            if not is_finite_number(value) or value < 0:
                issues.append(f"abnormal initial condition: {key} must be a non-negative "
                              f"finite number, got {value!r}")
            else:
                init[key] = float(value)
        if len(init) == 3 and is_finite_number(N) and N > 0:
            issue = initial_sum_issue(float(N), init)
            if issue:
                issues.append(issue)

        try:
            check_time_parameters(config.get("days"), config.get("dt"))
        except ValueError as exc:
            issues.append(str(exc))
        return issues

    def compute_r0(self):
        """Return the basic reproduction number R0 = beta / gamma."""
        if self.gamma == 0:
            raise ValueError("R0 undefined: gamma must be > 0")
        return self.beta / self.gamma

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays "S", "I", "R" (one value per day, day 0..days).
        """
        N, beta, gamma = self.N, self.beta, self.gamma

        def deriv(y):
            S, I, _ = y
            infection = beta * S * I / N
            return np.array([-infection, infection - gamma * I, gamma * I])

        traj = integrate_rk4(deriv, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {"S": traj[:, 0], "I": traj[:, 1], "R": traj[:, 2]}
