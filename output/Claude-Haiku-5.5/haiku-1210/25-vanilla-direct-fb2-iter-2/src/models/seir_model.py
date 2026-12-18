"""SEIR (Susceptible-Exposed-Infectious-Recovered) epidemic model."""
import numpy as np

from config import SEIR_DEFAULTS
from models.common import (check_nonnegative_keys, check_population, check_time_parameters,
                           initial_sum_issue, integrate_rk4, is_finite_number, merge_config)


class SEIRModel:
    """Deterministic SEIR model with effective transmission rate beta * r.

    dS/dt = -k*S*(I + c*E)/N
    dE/dt = k*S*(I + c*E)/N - sigma*E
    dI/dt = sigma*E - gamma*I
    dR/dt = gamma*I
    with k = beta*r and c = latent_infectivity (infectiousness during incubation).
    """

    def __init__(self, config=None):
        self.config = merge_config(SEIR_DEFAULTS, config)
        issues = self.check_parameters(self.config)
        if issues:
            raise ValueError("Invalid SEIR parameters: " + "; ".join(issues))
        c = self.config
        self.N = float(c["N"])
        self.beta = float(c["beta"])
        self.sigma = float(c["sigma"])
        self.gamma = float(c["gamma"])
        self.r = float(c["r"])
        self.latent_infectivity = float(c["latent_infectivity"])
        self.S0 = float(c["S0"])
        self.E0 = float(c["E0"])
        self.I0 = float(c["I0"])
        self.R0 = float(c["R0"])
        self.days, _ = check_time_parameters(c["days"], c["dt"])
        self.dt = float(c["dt"])

    @staticmethod
    def check_parameters(config):
        """Return a list of parameter problems (empty if valid)."""
        issues = []
        N = config.get("N")
        if not is_finite_number(N) or N <= 0:
            issues.append(f"abnormal population value: N must be positive, got {N!r}")
        issues += check_nonnegative_keys(
            config, ["beta", "r", "latent_infectivity"], label="parameter")
        for key in ("sigma", "gamma"):
            value = config.get(key)
            if not is_finite_number(value):
                issues.append(f"invalid rate: {key} must be a finite number, got {value!r}")
            elif value < 0:
                issues.append(f"negative rate: {key}={value} must be > 0")
            elif value == 0:
                issues.append(f"zero rate: {key}=0 is not allowed (must be > 0)")
        init = {}
        for key in ("S0", "E0", "I0", "R0"):
            value = config.get(key)
            if not is_finite_number(value) or value < 0:
                issues.append(f"abnormal initial condition: {key} must be a non-negative "
                              f"finite number, got {value!r}")
            else:
                init[key] = float(value)
        if len(init) == 4 and is_finite_number(N) and N > 0:
            issue = initial_sum_issue(float(N), init)
            if issue:
                issues.append(issue)
        try:
            check_time_parameters(config.get("days"), config.get("dt"))
        except ValueError as exc:
            issues.append(str(exc))
        return issues

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays "S", "E", "I", "R", "time" (one value per day) and
        "R0_basic", the basic reproduction number
        R0 = beta*r*(c/sigma + 1/gamma) (reduces to beta*r/gamma when c = 0).
        """
        k = self.beta * self.r
        c = self.latent_infectivity
        sigma, gamma, N = self.sigma, self.gamma, self.N

        def deriv(y):
            S, E, I, _ = y
            infection = k * S * (I + c * E) / N
            return np.array([-infection,
                             infection - sigma * E,
                             sigma * E - gamma * I,
                             gamma * I])

        traj = integrate_rk4(deriv, [self.S0, self.E0, self.I0, self.R0],
                             self.days, self.dt)
        r0_basic = self.beta * self.r * (c / sigma + 1.0 / gamma)
        return {
            "S": traj[:, 0],
            "E": traj[:, 1],
            "I": traj[:, 2],
            "R": traj[:, 3],
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(r0_basic),
        }
